"""Chatroom regression tests using real local TCP with bounded waits."""
import ast
import os
from pathlib import Path
import queue
import re
import socket
import subprocess
import sys
import threading
import unittest

ROOT = Path(__file__).resolve().parent
ENV = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")


def start_server(case, filename, port):
    # Refuse to run against an existing user server.
    with socket.socket() as probe:
        try:
            probe.bind(("127.0.0.1", port))
        except OSError as exc:
            raise RuntimeError(f"Test port {port} is occupied: {exc}") from exc
    proc = subprocess.Popen(
        [sys.executable, "-B", "-u", filename], cwd=ROOT, env=ENV,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8",
    )
    def cleanup():
        if proc.poll() is None:
            proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        proc.stdout.close()
    case.addCleanup(cleanup)
    ready = queue.Queue()
    threading.Thread(target=lambda: ready.put(proc.stdout.readline()), daemon=True).start()
    try:
        line = ready.get(timeout=5)
    except queue.Empty as exc:
        raise AssertionError("Server startup timed out") from exc
    case.assertIn(str(port), line, line)
    return proc


class Peer:
    def __init__(self, case, name):
        self.sock = socket.create_connection(("127.0.0.1", 5000), timeout=3)
        self.sock.settimeout(3)
        self.buffer = b""
        case.addCleanup(self.close)
        self.send(name)

    def send(self, text):
        self.sock.sendall((text + "\n").encode("utf-8"))

    def line(self):
        while b"\n" not in self.buffer:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise AssertionError("Unexpected connection closure")
            self.buffer += chunk
        line, self.buffer = self.buffer.split(b"\n", 1)
        return line.decode("utf-8").rstrip("\r")

    def close(self):
        self.sock.close()


class FeatureTests(unittest.TestCase):
    def test_python39_syntax(self):
        for path in ROOT.rglob("*.py"):
            with self.subTest(file=path.name):
                ast.parse(path.read_bytes(), filename=str(path), feature_version=(3, 9))

    def test_protocol(self):
        from protocol import encode_line, strip_line
        self.assertEqual(encode_line("你好"), "你好\n".encode("utf-8"))
        self.assertEqual(strip_line("hello\r\n"), "hello")

    def test_help(self):
        from features.help_feature import get_help_text
        import client
        for command in ("/help", "/list", "/msg", "/quit"):
            self.assertIn(command, get_help_text())
        self.assertTrue(callable(client.main))

    def test_nickname(self):
        from features.nickname import normalize_nickname, register_nickname
        clients, lock = {}, threading.Lock()
        self.assertEqual(normalize_nickname(" A01 "), "A01")
        self.assertFalse(register_nickname(clients, lock, object(), "")[0])
        self.assertTrue(register_nickname(clients, lock, object(), "A01")[0])
        self.assertFalse(register_nickname(clients, lock, object(), "A01")[0])
        self.assertEqual(len(clients), 1)

    def test_private_parser(self):
        from features.private_feature import parse_private_command, is_private_command
        self.assertEqual(parse_private_command("/msg B01 你好 123"), ("B01", "你好 123"))
        for text in ("/msg", "/msg B01", "/msg B01   "):
            self.assertEqual(parse_private_command(text), (None, None))
        self.assertTrue(is_private_command("/msg B01 hi"))
        self.assertFalse(is_private_command("/msgother"))


class Step1Tests(unittest.TestCase):
    def test_exchange(self):
        start_server(self, "step1_server.py", 5001)
        result = subprocess.run(
            [sys.executable, "-B", "step1_client.py"], cwd=ROOT, env=ENV,
            capture_output=True, text=True, encoding="utf-8", timeout=5,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("服务器已收到消息", result.stdout)


class ChatTests(unittest.TestCase):
    server_file = "server.py"
    client_file = "client.py"

    def setUp(self):
        start_server(self, self.server_file, 5000)

    def join_three(self):
        a = Peer(self, "A01")
        self.assertIn("A01", a.line())
        b = Peer(self, "B01")
        for peer in (a, b):
            self.assertIn("B01", peer.line())
        c = Peer(self, "C01")
        for peer in (a, b, c):
            self.assertIn("C01", peer.line())
        return a, b, c

    def test_t1_to_t5(self):
        a, b, c = self.join_three()
        for sender, name, text in ((a, "A01", "你好，聊天室！"), (b, "B01", "中文 123")):
            sender.send(text)
            for peer in (a, b, c):
                line = peer.line()
                self.assertIn(f"[{name}] {text}", line)
                if self.server_file == "server.py":
                    self.assertRegex(line, r"^\[\d{2}:\d{2}:\d{2}\]")
        c.send("/quit")
        for peer in (a, b):
            self.assertIn("C01 离开", peer.line())
        a.send("退出后继续聊天")
        for peer in (a, b):
            self.assertIn("退出后继续聊天", peer.line())

    def test_module_commands(self):
        if self.server_file != "server.py":
            self.skipTest("V1 has no module commands")
        a, b, c = self.join_three()
        duplicate = Peer(self, "A01")
        self.assertIn("已被使用", duplicate.line())
        empty = Peer(self, "   ")
        self.assertIn("不能为空", empty.line())
        a.send("/list")
        self.assertEqual(a.line(), "[在线用户] A01, B01, C01")
        a.send("/msg B01 秘密 123")
        self.assertEqual(b.line(), "[私聊] [A01] 秘密 123")
        self.assertEqual(a.line(), "[私聊->B01] 秘密 123")
        # The next third-party response must be a list, never the private message.
        c.send("/list")
        self.assertEqual(c.line(), "[在线用户] A01, B01, C01")
        for text, expected in (("/msg", "格式"), ("/msg nobody hi", "不在线"), ("/msg A01 hi", "不能给自己")):
            a.send(text)
            self.assertIn(expected, a.line())
        b.send("/list")
        self.assertEqual(b.line(), "[在线用户] A01, B01, C01")
        c.close()
        for peer in (a, b):
            self.assertIn("C01 离开", peer.line())
        a.send("/list")
        self.assertEqual(a.line(), "[在线用户] A01, B01")

    def test_real_client(self):
        script_input = "\nCLI\n/help\n/quit\n" if self.client_file == "client.py" else "\nCLI\n/quit\n"
        result = subprocess.run(
            [sys.executable, "-B", self.client_file], cwd=ROOT, env=ENV,
            input=script_input, capture_output=True, text=True, encoding="utf-8", timeout=5,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("已连接", result.stdout)
        if self.client_file == "client.py":
            self.assertIn("可用命令", result.stdout)
            self.assertIn("/msg", result.stdout)


class V1Tests(ChatTests):
    server_file = "server_v1.py"
    client_file = "client_v1.py"


if __name__ == "__main__":
    unittest.main(verbosity=2)
