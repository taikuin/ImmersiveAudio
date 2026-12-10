import socket
import threading
import time
import uvicorn
import webview
from app import app


def wait_for_server(host: str, port: int, timeout: float = 10.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.2):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def run_backend():
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info")


if __name__ == "__main__":
    server_thread = threading.Thread(target=run_backend, daemon=True)
    server_thread.start()

    wait_for_server("127.0.0.1", 8000)

    webview.create_window(
        title="Immersive Audio Controller",
        url="http://127.0.0.1:8000",
        width=1360,
        height=860,
        min_size=(1100, 720),
        background_color="#0f1117",
    )
    webview.start()