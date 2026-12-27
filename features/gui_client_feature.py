"""GUI 聊天客户端模块：浅色三栏 IM 风格 + tkinter + queue + threading。"""
import queue
import re
import socket
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

from features.filter_feature import filter_text
from features.help_feature import get_help_text
from features.length_feature import MAX_MESSAGE_LENGTH
from protocol import DEFAULT_CLIENT_HOST, PORT, encode_line

# ------------------------- 配色 -------------------------
BG_APP = "#F4F6FA"
BG_NAV = "#FFFFFF"
BG_SIDEBAR = "#F8FAFC"
BG_CHAT = "#F4F6FA"
BG_WHITE = "#FFFFFF"
BG_BUBBLE_OTHER = "#EEF2F7"
BG_BUBBLE_SELF = "#2F80ED"
BG_BUBBLE_SYSTEM = "#E2E8F0"
BG_INPUT_BAR = "#FFFFFF"
BG_SEARCH = "#F1F5F9"
BG_ACTIVE = "#EAF2FF"

FG_MAIN = "#1E293B"
FG_SUB = "#64748B"
FG_MUTED = "#94A3B8"
FG_SELF = "#FFFFFF"
FG_BLUE = "#2F80ED"
FG_GREEN = "#22C55E"
FG_RED = "#EF4444"

BORDER = "#E2E8F0"

AVATAR_COLORS = (
    "#60A5FA",
    "#F472B6",
    "#34D399",
    "#FBBF24",
    "#A78BFA",
    "#F87171",
    "#2DD4BF",
    "#FB923C",
)

# 【功能01】按服务器的 [HH:MM:SS] [昵称] 正文格式提取时间、发送者和消息内容。
GROUP_RE = re.compile(r"^\[(\d{2}:\d{2}:\d{2})\] \[(.*?)\] (.*)$")
PM_TO_RE = re.compile(r"^\[私聊->(.*?)\] (.*)$")
PM_FROM_RE = re.compile(r"^\[私聊\] \[(.*?)\] (.*)$")
JOIN_RE = re.compile(r"^\[系统\] (.*?) 加入了聊天室$")
RENAME_RE = re.compile(r"^\[系统\] (.*?) 改名为 (.*)$")
LEAVE_RE = re.compile(r"^\[系统\] (.*?) 离开了聊天室$")


class BubbleCanvas(tk.Canvas):
    """直接在 Canvas 上绘制圆角气泡，避免内部 Frame 遮住圆角。"""

    def __init__(
        self,
        parent,
        text,
        bg_bubble,
        fg_text,
        meta_text="",
        fg_meta=None,
        max_width=430,
        pad_x=12,
        pad_y=8,
        is_self=False,
    ):
        super().__init__(
            parent,
            bg=parent["bg"],
            highlightthickness=0,
            bd=0,
        )
        self.bg_bubble = bg_bubble

        font_main = ("Microsoft YaHei UI", 10)
        font_meta = ("Microsoft YaHei UI", 8)

        # 先创建正文并测量
        self.text_id = self.create_text(
            pad_x,
            pad_y,
            text=text,
            fill=fg_text,
            font=font_main,
            width=max_width - pad_x * 2,
            anchor="nw",
            justify="left",
        )
        self.update_idletasks()
        bbox = self.bbox(self.text_id) or (0, 0, 0, 0)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]

        total_w = max(tw + pad_x * 2, 64)
        total_h = th + pad_y * 2

        self.meta_id = None
        mw = mh = 0
        if meta_text:
            self.meta_id = self.create_text(
                0,
                0,
                text=meta_text,
                fill=fg_meta or fg_text,
                font=font_meta,
                anchor="se",
            )
            self.update_idletasks()
            mbbox = self.bbox(self.meta_id) or (0, 0, 0, 0)
            mw = mbbox[2] - mbbox[0]
            mh = mbbox[3] - mbbox[1]

            total_w = max(total_w, mw + pad_x * 2)
            total_h = th + pad_y * 2 + mh + 2

        self.configure(width=total_w, height=total_h)

        # 画圆角矩形背景
        self._draw_round_rect(
            1,
            1,
            total_w - 1,
            total_h - 1,
            radius=12,
            fill=bg_bubble,
            outline=bg_bubble,
        )

        # 重新定位正文/时间
        self.coords(self.text_id, pad_x, pad_y)
        if self.meta_id is not None:
            self.coords(
                self.meta_id,
                total_w - pad_x,
                total_h - pad_y,
            )

        # 保证文字在圆角背景上层
        self.tag_raise(self.text_id)
        if self.meta_id is not None:
            self.tag_raise(self.meta_id)

    def _draw_round_rect(self, x1, y1, x2, y2, radius=12, **kwargs):
        r = min(radius, (x2 - x1) / 2, (y2 - y1) / 2)
        points = [
            x1 + r, y1,
            x1 + r, y1,
            x2 - r, y1,
            x2 - r, y1,
            x2, y1,
            x2, y1 + r,
            x2, y1 + r,
            x2, y2 - r,
            x2, y2 - r,
            x2, y2,
            x2 - r, y2,
            x2 - r, y2,
            x1 + r, y2,
            x1 + r, y2,
            x1, y2,
            x1, y2 - r,
            x1, y2 - r,
            x1, y1 + r,
            x1, y1 + r,
            x1, y1,
        ]
        self.create_polygon(
            points,
            smooth=True,
            splinesteps=36,
            tags="bubble_bg",
            **kwargs,
        )


# 【功能17】tkinter 建界面，后台线程接收消息，队列把消息交给主线程更新控件。
# 阅读顺序：_connect -> _receive_loop -> _poll_queue -> _handle_incoming_line；发送看 _send_message。
class ChatGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Chatroom - 三人群聊")
        self.root.geometry("1080x700")
        self.root.minsize(920, 600)
        self.root.configure(bg=BG_APP)

        self.sock = None
        self.connected = False
        self.nickname = ""
        self.current_nav = "conversations"
        self.filter_mode = "all"
        self.search_var = tk.StringVar()

        # 【功能17】线程安全队列：接收线程只投递数据，界面主线程负责取出并显示。
        self.msg_queue = queue.Queue()

        # key = "group" 或 "pm:昵称"
        self.sessions = {"group": []}
        self.session_times = {"group": 0.0}
        self.current_session = "group"
        self.online_users = set()
        self.unread = {}

        self._setup_styles()
        self._build_main_ui()
        self._show_login_overlay()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(100, self._poll_queue)

    # ------------------------- 样式 -------------------------
    def _setup_styles(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(
            "Light.TEntry",
            fieldbackground=BG_SEARCH,
            foreground=FG_MAIN,
            insertcolor=FG_MAIN,
            bordercolor=BORDER,
            lightcolor=BG_SEARCH,
            darkcolor=BG_SEARCH,
            padding=6,
            relief="flat",
        )
        style.configure(
            "Primary.TButton",
            background=FG_BLUE,
            foreground="#FFFFFF",
            bordercolor=FG_BLUE,
            lightcolor=FG_BLUE,
            darkcolor=FG_BLUE,
            padding=(12, 6),
            relief="flat",
            font=("Microsoft YaHei UI", 9, "bold"),
        )
        style.map(
            "Primary.TButton",
            background=[("active", "#1D6FE0"), ("disabled", "#CBD5E1")],
            foreground=[("disabled", "#FFFFFF")],
        )
        style.configure(
            "Ghost.TButton",
            background=BG_WHITE,
            foreground=FG_SUB,
            bordercolor=BORDER,
            lightcolor=BG_WHITE,
            darkcolor=BG_WHITE,
            padding=(8, 5),
            relief="flat",
            font=("Microsoft YaHei UI", 9),
        )
        style.map(
            "Ghost.TButton",
            background=[("active", BG_ACTIVE)],
            foreground=[("active", FG_BLUE)],
        )

    # ------------------------- 主三栏布局 -------------------------
    def _build_main_ui(self):
        self.main_container = tk.Frame(self.root, bg=BG_APP)
        self.main_container.pack(fill=tk.BOTH, expand=True)

        # 1. 最左侧窄导航栏
        self.nav_bar = tk.Frame(self.main_container, bg=BG_NAV, width=64)
        self.nav_bar.pack(side=tk.LEFT, fill=tk.Y)
        self.nav_bar.pack_propagate(False)

        tk.Label(
            self.nav_bar,
            text="💬",
            bg=BG_NAV,
            fg=FG_BLUE,
            font=("Segoe UI Emoji", 20),
        ).pack(pady=(16, 10))

        self._build_nav_item("🗂", "会话", "conversations")
        self._build_nav_item("👥", "在线", "online")
        self._build_nav_item("⚙", "帮助", "help")

        tk.Button(
            self.nav_bar,
            text="⏻",
            bg=BG_NAV,
            fg=FG_SUB,
            activebackground=BG_ACTIVE,
            activeforeground=FG_BLUE,
            bd=0,
            font=("Segoe UI Symbol", 16),
            cursor="hand2",
            command=self._disconnect,
        ).pack(side=tk.BOTTOM, pady=16)

        # 2. 中间会话列表栏
        self.sidebar = tk.Frame(
            self.main_container,
            bg=BG_SIDEBAR,
            width=310,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        self.sidebar.pack(side=tk.LEFT, fill=tk.Y)
        self.sidebar.pack_propagate(False)

        self._build_sidebar()

        # 3. 右侧聊天主区域
        self.chat_panel = tk.Frame(self.main_container, bg=BG_CHAT)
        self.chat_panel.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self._build_chat_header()
        self._build_chat_messages()
        self._build_chat_input()

    def _build_nav_item(self, icon, text, key):
        frame = tk.Frame(self.nav_bar, bg=BG_NAV, cursor="hand2")
        frame.pack(fill=tk.X, pady=6)

        active = (self.current_nav == key)
        icon_bg = BG_ACTIVE if active else BG_NAV
        icon_fg = FG_BLUE if active else FG_SUB

        lbl_icon = tk.Label(
            frame,
            text=icon,
            bg=icon_bg,
            fg=icon_fg,
            font=("Segoe UI Emoji", 14),
            width=3,
            pady=6,
        )
        lbl_icon.pack()

        lbl_text = tk.Label(
            frame,
            text=text,
            bg=BG_NAV,
            fg=FG_BLUE if active else FG_MUTED,
            font=("Microsoft YaHei UI", 8),
        )
        lbl_text.pack(pady=(0, 4))

        for w in (frame, lbl_icon, lbl_text):
            w.bind("<Button-1>", lambda e, k=key: self._on_nav_click(k))

    def _on_nav_click(self, key):
        if key == "help":
            self._show_help()
            return
        self.current_nav = key
        for child in self.nav_bar.winfo_children():
            child.destroy()

        tk.Label(
            self.nav_bar,
            text="💬",
            bg=BG_NAV,
            fg=FG_BLUE,
            font=("Segoe UI Emoji", 20),
        ).pack(pady=(16, 10))
        self._build_nav_item("🗂", "会话", "conversations")
        self._build_nav_item("👥", "在线", "online")
        self._build_nav_item("⚙", "帮助", "help")
        tk.Button(
            self.nav_bar,
            text="⏻",
            bg=BG_NAV,
            fg=FG_SUB,
            activebackground=BG_ACTIVE,
            activeforeground=FG_BLUE,
            bd=0,
            font=("Segoe UI Symbol", 16),
            cursor="hand2",
            command=self._disconnect,
        ).pack(side=tk.BOTTOM, pady=16)

        if key == "online" and self.connected and self.sock:
            try:
                self.sock.sendall(encode_line("/list"))
            except OSError:
                pass
        self._render_sidebar()

    # ------------------------- 中间会话列表 -------------------------
    def _build_sidebar(self):
        top = tk.Frame(self.sidebar, bg=BG_WHITE)
        top.pack(fill=tk.X)

        tk.Label(
            top,
            text="CONVERSATIONS",
            bg=BG_WHITE,
            fg=FG_BLUE,
            font=("Microsoft YaHei UI", 11, "bold"),
        ).pack(side=tk.LEFT, padx=14, pady=12)

        self.me_badge_var = tk.StringVar(value="")
        tk.Label(
            top,
            textvariable=self.me_badge_var,
            bg=BG_WHITE,
            fg=FG_SUB,
            font=("Microsoft YaHei UI", 8),
        ).pack(side=tk.RIGHT, padx=10)

        search_wrap = tk.Frame(self.sidebar, bg=BG_WHITE, padx=12, pady=8)
        search_wrap.pack(fill=tk.X)

        self.search_entry = tk.Entry(
            search_wrap,
            textvariable=self.search_var,
            bg=BG_SEARCH,
            fg=FG_MAIN,
            insertbackground=FG_MAIN,
            relief="flat",
            font=("Microsoft YaHei UI", 9),
        )
        self.search_entry.pack(fill=tk.X, ipady=6, padx=2)
        self.search_entry.insert(0, "🔍  搜索会话或成员...")
        self.search_entry.bind("<FocusIn>", self._clear_search_placeholder)
        self.search_entry.bind("<FocusOut>", self._restore_search_placeholder)
        self.search_entry.bind("<KeyRelease>", lambda e: self._render_sidebar())

        tabs = tk.Frame(self.sidebar, bg=BG_WHITE)
        tabs.pack(fill=tk.X, padx=10, pady=(0, 8))

        for text, mode in (
            ("All", "all"),
            ("Unread", "unread"),
            ("Group", "group"),
            ("Online", "online"),
        ):
            active = (self.filter_mode == mode)
            btn = tk.Label(
                tabs,
                text=text,
                bg=FG_BLUE if active else BG_SEARCH,
                fg="#FFFFFF" if active else FG_SUB,
                font=("Microsoft YaHei UI", 8, "bold" if active else "normal"),
                padx=8,
                pady=4,
                cursor="hand2",
            )
            btn.pack(side=tk.LEFT, padx=(0, 6))
            btn.bind("<Button-1>", lambda e, m=mode: self._set_filter_mode(m))

        list_wrap = tk.Frame(self.sidebar, bg=BG_SIDEBAR)
        list_wrap.pack(fill=tk.BOTH, expand=True)

        self.sidebar_canvas = tk.Canvas(
            list_wrap, bg=BG_SIDEBAR, highlightthickness=0, bd=0
        )
        scrollbar = ttk.Scrollbar(
            list_wrap, orient=tk.VERTICAL, command=self.sidebar_canvas.yview
        )
        self.sidebar_canvas.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.sidebar_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.sidebar_list = tk.Frame(self.sidebar_canvas, bg=BG_SIDEBAR)
        self.sidebar_window = self.sidebar_canvas.create_window(
            (0, 0), window=self.sidebar_list, anchor="nw"
        )

        self.sidebar_list.bind(
            "<Configure>",
            lambda e: self.sidebar_canvas.configure(
                scrollregion=self.sidebar_canvas.bbox("all")
            ),
        )
        self.sidebar_canvas.bind(
            "<Configure>",
            lambda e: self.sidebar_canvas.itemconfigure(
                self.sidebar_window, width=e.width
            ),
        )

    def _clear_search_placeholder(self, event):
        if self.search_entry.get().startswith("🔍"):
            self.search_entry.delete(0, tk.END)

    def _restore_search_placeholder(self, event):
        if not self.search_entry.get().strip():
            self.search_entry.delete(0, tk.END)
            self.search_entry.insert(0, "🔍  搜索会话或成员...")

    def _set_filter_mode(self, mode):
        self.filter_mode = mode
        parent = self.sidebar.winfo_children()[2]
        for child in parent.winfo_children():
            child.destroy()
        for text, m in (
            ("All", "all"),
            ("Unread", "unread"),
            ("Group", "group"),
            ("Online", "online"),
        ):
            active = (self.filter_mode == m)
            btn = tk.Label(
                parent,
                text=text,
                bg=FG_BLUE if active else BG_SEARCH,
                fg="#FFFFFF" if active else FG_SUB,
                font=("Microsoft YaHei UI", 8, "bold" if active else "normal"),
                padx=8,
                pady=4,
                cursor="hand2",
            )
            btn.pack(side=tk.LEFT, padx=(0, 6))
            btn.bind("<Button-1>", lambda e, mm=m: self._set_filter_mode(mm))
        self._render_sidebar()

    # ------------------------- 右侧顶部标题 -------------------------
    def _build_chat_header(self):
        header = tk.Frame(
            self.chat_panel,
            bg=BG_WHITE,
            height=64,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        header.pack(fill=tk.X)
        header.pack_propagate(False)

        left_info = tk.Frame(header, bg=BG_WHITE)
        left_info.pack(side=tk.LEFT, padx=16)

        self.chat_title_var = tk.StringVar(value="群聊大厅")
        tk.Label(
            left_info,
            textvariable=self.chat_title_var,
            bg=BG_WHITE,
            fg=FG_MAIN,
            font=("Microsoft YaHei UI", 12, "bold"),
        ).pack(anchor="w", pady=(8, 0))

        status_row = tk.Frame(left_info, bg=BG_WHITE)
        status_row.pack(anchor="w")

        self.status_dot = tk.Label(
            status_row,
            text="●",
            bg=BG_WHITE,
            fg=FG_GREEN,
            font=("Microsoft YaHei UI", 9),
        )
        self.status_dot.pack(side=tk.LEFT)

        self.chat_subtitle_var = tk.StringVar(value="online")
        tk.Label(
            status_row,
            textvariable=self.chat_subtitle_var,
            bg=BG_WHITE,
            fg=FG_MUTED,
            font=("Microsoft YaHei UI", 8),
        ).pack(side=tk.LEFT, padx=4)

        right_btns = tk.Frame(header, bg=BG_WHITE)
        right_btns.pack(side=tk.RIGHT, padx=12)

        for text, cmd in (
            ("在线列表", self._send_list),
            ("whoami", lambda: self._send_quick("/whoami")),
            ("帮助", self._show_help),
        ):
            ttk.Button(
                right_btns, text=text, style="Ghost.TButton", command=cmd
            ).pack(side=tk.LEFT, padx=4)

    # ------------------------- 右侧消息区 -------------------------
    def _build_chat_messages(self):
        wrap = tk.Frame(self.chat_panel, bg=BG_CHAT)
        wrap.pack(fill=tk.BOTH, expand=True)

        self.msg_canvas = tk.Canvas(
            wrap, bg=BG_CHAT, highlightthickness=0, bd=0
        )
        scrollbar = ttk.Scrollbar(
            wrap, orient=tk.VERTICAL, command=self.msg_canvas.yview
        )
        self.msg_canvas.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.msg_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.msg_frame = tk.Frame(self.msg_canvas, bg=BG_CHAT)
        self.msg_window = self.msg_canvas.create_window(
            (0, 0), window=self.msg_frame, anchor="nw"
        )

        self.msg_frame.bind(
            "<Configure>",
            lambda e: self.msg_canvas.configure(
                scrollregion=self.msg_canvas.bbox("all")
            ),
        )
        self.msg_canvas.bind(
            "<Configure>",
            lambda e: self.msg_canvas.itemconfigure(
                self.msg_window, width=e.width
            ),
        )
        self.msg_canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    # ------------------------- 右侧底部输入栏 -------------------------
    def _build_chat_input(self):
        bottom = tk.Frame(self.chat_panel, bg=BG_CHAT)
        bottom.pack(fill=tk.X, padx=16, pady=(8, 14))

        bar = tk.Frame(
            bottom,
            bg=BG_INPUT_BAR,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        bar.pack(fill=tk.X)

        tk.Label(
            bar,
            text="😊",
            bg=BG_INPUT_BAR,
            fg=FG_MUTED,
            font=("Segoe UI Emoji", 14),
        ).pack(side=tk.LEFT, padx=(10, 4))

        self.msg_entry = tk.Entry(
            bar,
            bg=BG_INPUT_BAR,
            fg=FG_MAIN,
            insertbackground=FG_MAIN,
            relief="flat",
            font=("Microsoft YaHei UI", 10),
        )
        self.msg_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=9, padx=4)
        self.msg_entry.bind("<Return>", self._send_message)

        self.send_btn = tk.Button(
            bar,
            text="➤",
            bg=BG_INPUT_BAR,
            fg=FG_BLUE,
            activebackground=BG_ACTIVE,
            activeforeground=FG_BLUE,
            bd=0,
            font=("Segoe UI Symbol", 14, "bold"),
            cursor="hand2",
            command=self._send_message,
        )
        self.send_btn.pack(side=tk.RIGHT, padx=(4, 6))

        tk.Button(
            bar,
            text="⋯",
            bg=BG_INPUT_BAR,
            fg=FG_MUTED,
            bd=0,
            font=("Segoe UI Symbol", 14),
            cursor="hand2",
            command=self._show_help,
        ).pack(side=tk.RIGHT, padx=4)

    # ------------------------- 登录浮层 -------------------------
    def _show_login_overlay(self):
        self.login_overlay = tk.Frame(self.root, bg=BG_APP)
        self.login_overlay.place(relx=0, rely=0, relwidth=1, relheight=1)

        card = tk.Frame(
            self.login_overlay,
            bg=BG_WHITE,
            highlightbackground=BORDER,
            highlightthickness=1,
            padx=28,
            pady=24,
        )
        card.place(relx=0.5, rely=0.5, anchor="center")

        tk.Label(
            card,
            text="连接聊天室",
            bg=BG_WHITE,
            fg=FG_BLUE,
            font=("Microsoft YaHei UI", 15, "bold"),
        ).pack(anchor="w", pady=(0, 14))

        self.host_entry = self._login_field(card, "服务器 IP", DEFAULT_CLIENT_HOST)
        self.port_entry = self._login_field(card, "端口", str(PORT))
        self.nick_entry = self._login_field(card, "昵称", "")

        ttk.Button(
            card,
            text="进入聊天室",
            style="Primary.TButton",
            command=self._connect,
        ).pack(fill=tk.X, pady=(16, 0))

        tk.Label(
            card,
            text="本机测试 IP 保持 127.0.0.1，端口 5000",
            bg=BG_WHITE,
            fg=FG_MUTED,
            font=("Microsoft YaHei UI", 8),
        ).pack(pady=(10, 0))

    def _login_field(self, parent, label, default):
        tk.Label(
            parent,
            text=label,
            bg=BG_WHITE,
            fg=FG_SUB,
            font=("Microsoft YaHei UI", 9),
        ).pack(anchor="w", pady=(6, 2))
        entry = ttk.Entry(parent, width=32, style="Light.TEntry")
        entry.insert(0, default)
        entry.pack(fill=tk.X)
        return entry

    # ------------------------- 头像绘制 -------------------------
    def _avatar_color(self, name):
        if not name:
            return AVATAR_COLORS[0]
        total = sum(ord(ch) for ch in name)
        return AVATAR_COLORS[total % len(AVATAR_COLORS)]

    def _make_avatar(
        self, parent, name, size=38, bg=BG_SIDEBAR, command=None, online=False
    ):
        canvas = tk.Canvas(
            parent,
            width=size,
            height=size,
            bg=bg,
            highlightthickness=0,
            bd=0,
            cursor="hand2" if command else "",
        )
        color = self._avatar_color(name)
        canvas.create_oval(1, 1, size - 1, size - 1, fill=color, outline=color)

        text = name.strip()[0].upper() if name and name.strip() else "?"
        canvas.create_text(
            size / 2,
            size / 2,
            text=text,
            fill="#FFFFFF",
            font=("Microsoft YaHei UI", max(10, size // 3), "bold"),
        )

        if online:
            r = max(4, size // 8)
            cx = size - r - 1
            cy = size - r - 1
            canvas.create_oval(
                cx - r,
                cy - r,
                cx + r,
                cy + r,
                fill=FG_GREEN,
                outline=BG_SIDEBAR,
                width=2,
            )

        if command:
            canvas.bind("<Button-1>", lambda e: command())
        return canvas

    # ------------------------- 侧边栏渲染 -------------------------
    def _last_preview(self, key):
        items = self.sessions.get(key, [])
        for item in reversed(items):
            if item.get("type") in ("self", "other"):
                sender = item.get("sender", "")
                text = item.get("text", "")
                if item.get("type") == "self":
                    return f"You: {text}"
                return f"{sender}: {text}"
        return "开始聊天吧"

    def _render_sidebar(self):
        for child in self.sidebar_list.winfo_children():
            child.destroy()

        keyword = self.search_var.get().strip()
        if keyword.startswith("🔍"):
            keyword = ""

        show_group = True
        if self.filter_mode == "online":
            show_group = False
        if keyword and "群" not in keyword and "group" not in keyword.lower():
            show_group = False

        if show_group and (
            self.filter_mode != "unread" or self.unread.get("group", 0) > 0
        ):
            self._make_session_card(
                parent=self.sidebar_list,
                key="group",
                title="群聊大厅",
                subtitle=self._last_preview("group"),
                time_text=self._session_time_text("group"),
                unread_count=self.unread.get("group", 0),
                avatar_text="群",
                online=True,
            ).pack(fill=tk.X, padx=8, pady=4)

        members = sorted(u for u in self.online_users if u != self.nickname)
        for name in members:
            key = f"pm:{name}"
            if keyword and keyword.lower() not in name.lower():
                continue
            unread_count = self.unread.get(key, 0)
            if self.filter_mode == "unread" and unread_count == 0:
                continue
            self._make_session_card(
                parent=self.sidebar_list,
                key=key,
                title=name,
                subtitle=self._last_preview(key),
                time_text=self._session_time_text(key),
                unread_count=unread_count,
                avatar_text=name,
                online=True,
            ).pack(fill=tk.X, padx=8, pady=4)

        if not self.connected:
            tk.Label(
                self.sidebar_list,
                text="请先连接服务器",
                bg=BG_SIDEBAR,
                fg=FG_MUTED,
                font=("Microsoft YaHei UI", 9),
            ).pack(pady=20)

    def _session_time_text(self, key):
        ts = self.session_times.get(key, 0.0)
        if not ts:
            return ""
        return time.strftime("%H:%M", time.localtime(ts))

    def _make_session_card(
        self,
        parent,
        key,
        title,
        subtitle,
        time_text,
        unread_count,
        avatar_text,
        online=False,
    ):
        selected = (self.current_session == key)
        bg = BG_ACTIVE if selected else BG_WHITE

        card = tk.Frame(
            parent,
            bg=bg,
            highlightbackground=BORDER,
            highlightthickness=1,
            cursor="hand2",
        )

        avatar = self._make_avatar(
            card,
            avatar_text,
            size=42,
            bg=bg,
            command=lambda k=key: self.switch_session(k),
            online=online,
        )
        avatar.pack(side=tk.LEFT, padx=(10, 10), pady=10)

        info = tk.Frame(card, bg=bg)
        info.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, pady=8)

        row_top = tk.Frame(info, bg=bg)
        row_top.pack(fill=tk.X)

        tk.Label(
            row_top,
            text=title,
            bg=bg,
            fg=FG_MAIN,
            font=("Microsoft YaHei UI", 9, "bold"),
            anchor="w",
        ).pack(side=tk.LEFT)

        if time_text:
            tk.Label(
                row_top,
                text=time_text,
                bg=bg,
                fg=FG_MUTED,
                font=("Microsoft YaHei UI", 8),
            ).pack(side=tk.RIGHT)

        tk.Label(
            info,
            text=subtitle[:26] + ("..." if len(subtitle) > 26 else ""),
            bg=bg,
            fg=FG_BLUE if subtitle.startswith("You:") else FG_MUTED,
            font=("Microsoft YaHei UI", 8),
            anchor="w",
        ).pack(fill=tk.X, pady=(4, 0))

        if unread_count > 0:
            badge = tk.Label(
                card,
                text=str(unread_count),
                bg=FG_BLUE,
                fg="#FFFFFF",
                font=("Microsoft YaHei UI", 8, "bold"),
                padx=6,
                pady=1,
            )
            badge.pack(side=tk.RIGHT, padx=10)

        for w in (card, info, row_top):
            w.bind("<Button-1>", lambda e, k=key: self.switch_session(k))

        return card

    # ------------------------- 会话切换 -------------------------
    def switch_session(self, key):
        if not key.startswith("pm:"):
            key = "group"
        else:
            target = key.split(":", 1)[1]
            if target == self.nickname:
                messagebox.showinfo("提示", "不能和自己私聊。")
                return

        self.current_session = key
        self.sessions.setdefault(key, [])
        self.unread.pop(key, None)

        self._update_header()
        self._render_sidebar()
        self._render_current_session()

    def open_private_chat(self, username):
        if not username:
            return
        if username == self.nickname:
            messagebox.showinfo("提示", "不能和自己私聊。")
            return
        self.switch_session(f"pm:{username}")

    def _update_header(self):
        if not self.connected:
            self.chat_title_var.set("未连接")
            self.chat_subtitle_var.set("offline")
            self.status_dot.configure(fg=FG_RED)
            return

        if self.current_session == "group":
            self.chat_title_var.set("群聊大厅")
            self.chat_subtitle_var.set(f"online · {len(self.online_users)} 人在线")
        else:
            target = self.current_session.split(":", 1)[1]
            self.chat_title_var.set(target)
            self.chat_subtitle_var.set("online · 点击头像或此处直接私聊")
        self.status_dot.configure(fg=FG_GREEN)

    # ------------------------- 消息区渲染 -------------------------
    def _render_current_session(self):
        for child in self.msg_frame.winfo_children():
            child.destroy()

        items = self.sessions.get(self.current_session, [])
        if items:
            self._add_date_divider("Today")

        for item in items:
            self._render_message_item(item)

        self.root.update_idletasks()
        self.msg_canvas.yview_moveto(1.0)

    def _add_date_divider(self, text):
        row = tk.Frame(self.msg_frame, bg=BG_CHAT)
        row.pack(fill=tk.X, pady=(12, 4))
        tk.Label(
            row,
            text=text,
            bg=BG_CHAT,
            fg=FG_MUTED,
            font=("Microsoft YaHei UI", 8),
        ).pack(anchor="center")

    def _render_message_item(self, item):
        kind = item.get("type", "other")

        if kind == "system":
            row = tk.Frame(self.msg_frame, bg=BG_CHAT)
            row.pack(fill=tk.X, pady=6, padx=12)
            tk.Label(
                row,
                text=item.get("text", ""),
                bg=BG_BUBBLE_SYSTEM,
                fg=FG_SUB,
                font=("Microsoft YaHei UI", 8),
                padx=10,
                pady=4,
            ).pack(anchor="center")
            return

        sender = item.get("sender", "")
        text = item.get("text", "")
        timestamp = item.get("time", "")
        is_pm = item.get("is_pm", False)

        row = tk.Frame(self.msg_frame, bg=BG_CHAT)
        row.pack(fill=tk.X, padx=16, pady=6)

        if kind == "self":
            # 自己：头像在最右，气泡在头像左侧 => [气泡][头像]
            avatar = self._make_avatar(
                row,
                self.nickname or "Me",
                size=32,
                bg=BG_CHAT,
            )
            avatar.pack(side=tk.RIGHT, padx=(8, 0), anchor="n")

            content = tk.Frame(row, bg=BG_CHAT)
            content.pack(side=tk.RIGHT, anchor="e")

            meta = f"{timestamp} ✓✓" if timestamp else "✓✓"
            bubble = BubbleCanvas(
                content,
                text=text,
                bg_bubble=BG_BUBBLE_SELF,
                fg_text=FG_SELF,
                meta_text=meta,
                fg_meta="#DCEBFF",
                is_self=True,
            )
            bubble.pack(anchor="e")

        else:
            # 对方：头像在最左，气泡在头像右侧 => [头像][气泡]
            avatar = self._make_avatar(
                row,
                sender or "?",
                size=32,
                bg=BG_CHAT,
                command=(
                    (lambda s=sender: self.open_private_chat(s))
                    if sender else None
                ),
                online=(sender in self.online_users),
            )
            avatar.pack(side=tk.LEFT, padx=(0, 8), anchor="n")

            content = tk.Frame(row, bg=BG_CHAT)
            content.pack(side=tk.LEFT, anchor="w")

            if sender:
                lbl_name = tk.Label(
                    content,
                    text=sender,
                    bg=BG_CHAT,
                    fg=FG_SUB,
                    font=("Microsoft YaHei UI", 8),
                    cursor="hand2",
                )
                lbl_name.pack(anchor="w", pady=(0, 2))
                lbl_name.bind(
                    "<Button-1>",
                    lambda e, s=sender: self.open_private_chat(s),
                )

            bubble_bg = "#EDE9FE" if is_pm else BG_BUBBLE_OTHER
            bubble = BubbleCanvas(
                content,
                text=text,
                bg_bubble=bubble_bg,
                fg_text=FG_MAIN,
                meta_text=timestamp,
                fg_meta=FG_MUTED,
            )
            bubble.pack(anchor="w")

    def _on_mousewheel(self, event):
        try:
            delta = int(-1 * (event.delta / 120))
            self.msg_canvas.yview_scroll(delta, "units")
        except Exception:
            pass

    # ------------------------- 连接与断开 -------------------------
    # 登录：检查输入，连接服务器并发送昵称，成功后启动后台接收线程。
    def _connect(self):
        host = self.host_entry.get().strip() or DEFAULT_CLIENT_HOST
        nickname = self.nick_entry.get().strip()

        try:
            port = int(self.port_entry.get().strip())
        except ValueError:
            messagebox.showerror("错误", "端口必须是数字。")
            return

        if not nickname:
            messagebox.showerror("错误", "昵称不能为空。")
            return

        # 【功能06】GUI 注册前限制昵称最多 20 个字符；服务器还会检查长度和重名。
        if len(nickname) > 20:
            messagebox.showerror("错误", "昵称过长，最多 20 个字符。")
            return

        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(5)
            sock.connect((host, port))
            sock.settimeout(None)
            sock.sendall(encode_line(nickname))
        except OSError as e:
            messagebox.showerror("连接失败", str(e))
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass
            return

        self.sock = sock
        self.nickname = nickname
        self.connected = True
        self.online_users = {nickname}
        self.sessions = {"group": []}
        self.session_times = {"group": time.time()}
        self.current_session = "group"
        self.unread = {}

        self.me_badge_var.set(f"我：{nickname}")
        self._add_system_to_session(
            "group", f"已连接 {host}:{port}，昵称：{nickname}"
        )
        self._add_system_to_session(
            "group", "[系统] 欢迎来到群聊大厅，点击左侧头像可直接私聊。"
        )

        self.login_overlay.place_forget()
        self.send_btn.configure(state=tk.NORMAL)
        self._update_header()
        self._render_sidebar()
        self._render_current_session()

        threading.Thread(
            target=self._receive_loop,
            args=(sock,),
            daemon=True,
        ).start()

        try:
            sock.sendall(encode_line("/list"))
        except OSError:
            pass

    # 【功能17】后台接收：网络读取会等待数据，因此放在后台；结果放入队列，不直接操作控件。
    def _receive_loop(self, sock):
        reader = None
        try:
            reader = sock.makefile("r", encoding="utf-8", newline="\n")
            for line in reader:
                self.msg_queue.put(("line", line.rstrip("\r\n")))
        except (OSError, UnicodeDecodeError) as e:
            self.msg_queue.put(("sys", f"连接异常：{e}"))
        finally:
            if reader is not None:
                try:
                    reader.close()
                except OSError:
                    pass
            self.msg_queue.put(("disconnected", "连接已断开"))

    # 【功能17】主线程用 get_nowait() 取出已有消息；队列为空就结束本轮，不阻塞界面。
    def _poll_queue(self):
        try:
            while True:
                kind, payload = self.msg_queue.get_nowait()
                if kind == "line":
                    self._handle_incoming_line(payload)
                elif kind == "sys":
                    self._add_system_to_session(self.current_session, payload)
                    self._render_current_session()
                elif kind == "disconnected":
                    self._handle_disconnected(payload)
        except queue.Empty:
            pass

        # 【功能17】窗口仍存在时用 root.after() 安排 100 毫秒后再次轮询，让界面继续响应。
        if self.root.winfo_exists():
            self.root.after(100, self._poll_queue)

    def _handle_disconnected(self, reason="连接已断开"):
        was_connected = self.connected
        self.connected = False
        self.send_btn.configure(state=tk.DISABLED)

        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None

        if was_connected:
            self._add_system_to_session("group", reason)
            self.nickname = ""
            self.online_users = set()
            self.current_session = "group"
            self.me_badge_var.set("")
            self._update_header()
            self._render_sidebar()
            self._render_current_session()
            self._show_login_overlay()

    # ------------------------- 解析服务器行 -------------------------
    # 识别服务器发来的在线列表、身份回复、私聊、改名/上下线通知或群聊，再更新界面。
    def _handle_incoming_line(self, line):
        if line.startswith("[在线用户] "):
            raw = line[len("[在线用户] "):].strip()
            names = [n.strip() for n in raw.split(",") if n.strip()]
            self.online_users = set(names)
            if self.nickname:
                self.online_users.add(self.nickname)
            self._render_sidebar()
            self._update_header()
            return

        if line.startswith("当前昵称："):
            self._add_system_to_session(self.current_session, line)
            self._render_current_session()
            return

        # 【功能08】将服务器返回的私聊确认显示为自己发出的消息，放到目标昵称对应的会话。
        m = PM_TO_RE.match(line)
        if m:
            target, text = m.group(1), m.group(2)
            key = f"pm:{target}"
            self.sessions.setdefault(key, [])
            self._append_message(
                key,
                {
                    "type": "self",
                    "sender": self.nickname,
                    "text": text,
                    "time": time.strftime("%H:%M"),
                    "is_pm": True,
                },
            )
            if self.current_session == key:
                self._render_current_session()
            else:
                self.unread[key] = self.unread.get(key, 0) + 1
                self._render_sidebar()
            return

        # 【功能08】将收到的私聊放到发送者对应的会话；未打开的会话增加未读数。
        m = PM_FROM_RE.match(line)
        if m:
            sender, text = m.group(1), m.group(2)
            key = f"pm:{sender}"
            self.sessions.setdefault(key, [])
            self._append_message(
                key,
                {
                    "type": "other",
                    "sender": sender,
                    "text": text,
                    "time": time.strftime("%H:%M"),
                    "is_pm": True,
                },
            )
            if self.current_session == key:
                self._render_current_session()
            else:
                self.unread[key] = self.unread.get(key, 0) + 1
                self._render_sidebar()
            return

        m = RENAME_RE.match(line)
        if m:
            old_name, new_name = m.groups()
            if old_name == self.nickname:
                self.nickname = new_name
                self.me_badge_var.set(f"我：{new_name}")
            self.online_users.discard(old_name)
            self.online_users.add(new_name)

            # 改名后继续使用原私聊记录、会话时间和未读数。
            old_key, new_key = f"pm:{old_name}", f"pm:{new_name}"
            if old_key in self.sessions:
                self.sessions[new_key] = self.sessions.pop(old_key)
                if old_key in self.session_times:
                    self.session_times[new_key] = self.session_times.pop(old_key)
                if self.current_session == old_key:
                    self.current_session = new_key
                if old_key in self.unread:
                    self.unread[new_key] = self.unread.pop(old_key)
            self._add_system_to_session(self.current_session, line)
            self._render_sidebar()
            self._update_header()
            self._render_current_session()
            return

        m = JOIN_RE.match(line)
        if m:
            name = m.group(1)
            self.online_users.add(name)
            self._add_system_to_session("group", line)
            self._render_sidebar()
            self._update_header()
            if self.current_session == "group":
                self._render_current_session()
            return

        m = LEAVE_RE.match(line)
        if m:
            name = m.group(1)
            self.online_users.discard(name)
            self._add_system_to_session("group", line)
            self._render_sidebar()
            self._update_header()
            if self.current_session == "group":
                self._render_current_session()
            return

        # 【功能01】解析服务器群聊时间戳；收到的是时分秒，气泡里截取前 5 位显示 HH:MM。
        m = GROUP_RE.match(line)
        if m:
            timestamp, sender, text = m.groups()
            short_time = timestamp[:5]
            self._append_message(
                "group",
                {
                    "type": "other",
                    "sender": sender,
                    "text": text,
                    "time": short_time,
                },
            )
            if self.current_session == "group":
                self._render_current_session()
            else:
                self.unread["group"] = self.unread.get("group", 0) + 1
                self._render_sidebar()
            return

        self._add_system_to_session(self.current_session, line)
        self._render_current_session()

    # ------------------------- 会话数据 -------------------------
    def _append_message(self, session_key, item):
        self.sessions.setdefault(session_key, [])
        self.sessions[session_key].append(item)
        self.session_times[session_key] = time.time()
        if len(self.sessions[session_key]) > 200:
            self.sessions[session_key] = self.sessions[session_key][-200:]

    def _add_system_to_session(self, session_key, text):
        self._append_message(
            session_key,
            {
                "type": "system",
                "text": text,
                "time": "",
            },
        )

    # ------------------------- 发送 -------------------------
    def _send_list(self):
        if self.connected:
            self._send_quick("/list")

    def _send_quick(self, command):
        self.msg_entry.delete(0, tk.END)
        self.msg_entry.insert(0, command)
        self._send_message()

    # 发送入口：连接检查 -> 空消息检查 -> 本地命令 -> 正文长度检查 -> 发送并更新会话。
    def _send_message(self, event=None):
        if not self.connected or self.sock is None:
            return

        text = self.msg_entry.get().strip()
        # 【功能02】上方 strip() 已去掉首尾空白；为空则不发送。
        if not text:
            return

        if text == "/quit":
            try:
                self.sock.sendall(encode_line("/quit"))
            except OSError:
                pass
            self.msg_entry.delete(0, tk.END)
            self._disconnect(send_quit=False)
            return

        # 【功能03】只在本地会话显示帮助，然后返回，不向服务器发送 /help。
        if text == "/help":
            self._show_help()
            self.msg_entry.delete(0, tk.END)
            return

        try:
            if self.current_session == "group":
                # 【功能04】群聊正文最多 200 个字符；命令交给服务器对应分支检查。
                if not text.startswith("/") and len(text) > MAX_MESSAGE_LENGTH:
                    self._add_system_to_session(
                        "group", f"消息过长，最多 {MAX_MESSAGE_LENGTH} 个字符。"
                    )
                    self._render_current_session()
                    self.msg_entry.delete(0, tk.END)
                    return

                self.sock.sendall(encode_line(text))

                if not text.startswith("/"):
                    # 【功能09、15】服务器不回显本人群聊，因此本地过滤敏感词后显示自己的消息。
                    filtered = filter_text(text)
                    self._append_message(
                        "group",
                        {
                            "type": "self",
                            "sender": self.nickname,
                            "text": filtered,
                            "time": time.strftime("%H:%M"),
                        },
                    )
                    self._render_current_session()
                    self._render_sidebar()

            else:
                target = self.current_session.split(":", 1)[1]
                if text.startswith("/"):
                    self.sock.sendall(encode_line(text))
                else:
                    # 【功能04】私聊也只检查正文长度，上限同为 200 个字符。
                    if len(text) > MAX_MESSAGE_LENGTH:
                        self._add_system_to_session(
                            self.current_session,
                            f"私聊内容过长，最多 {MAX_MESSAGE_LENGTH} 个字符。",
                        )
                        self._render_current_session()
                        self.msg_entry.delete(0, tk.END)
                        return
                    # 【功能08】私聊窗口的输入拼成 /pm 目标昵称 正文；显示等待服务器确认。
                    self.sock.sendall(encode_line(f"/pm {target} {text}"))
        except OSError as e:
            self._add_system_to_session(self.current_session, f"发送失败：{e}")
            self._render_current_session()
            return

        self.msg_entry.delete(0, tk.END)

    # 【功能03】get_help_text() 提供帮助正文；这里只写入当前 GUI 会话并刷新显示。
    def _show_help(self):
        self._add_system_to_session(self.current_session, get_help_text())
        self._render_current_session()

    def _disconnect(self, send_quit=True):
        if self.sock is not None:
            if send_quit and self.connected:
                try:
                    self.sock.sendall(encode_line("/quit"))
                except OSError:
                    pass
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None

        if self.connected:
            self.connected = False
            self.send_btn.configure(state=tk.DISABLED)
            self.nickname = ""
            self.online_users = set()
            self.current_session = "group"
            self.me_badge_var.set("")
            self._update_header()
            self._render_sidebar()
            self._render_current_session()
            self._show_login_overlay()

    def _on_close(self):
        self._disconnect(send_quit=True)
        self.root.destroy()
