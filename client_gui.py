"""GUI 聊天客户端入口。"""
import tkinter as tk

from features.gui_client_feature import ChatGUI


def main():
    root = tk.Tk()
    ChatGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()