import socket
 
HOST = "127.0.0.1"
PORT = 5001
 
with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
    server.bind((HOST, PORT))
    server.listen(1)
    print(f"服务端已启动：{HOST}:{PORT}")
    print("等待客户端连接……")
    conn, address = server.accept()
    with conn:
        print("客户端已连接：", address)
        data = conn.recv(1024)
        print("客户端发送：", data.decode("utf-8"))
        conn.sendall("服务器已收到消息".encode("utf-8"))
