"""第一关：最小 TCP 客户端。请先启动 step1_server.py。"""
import socket

HOST = "127.0.0.1"
PORT = 5001

with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
    client.connect((HOST, PORT))
    client.sendall("你好，服务器！".encode("utf-8"))
    reply = client.recv(1024)
    print("服务器回复：", reply.decode("utf-8"))