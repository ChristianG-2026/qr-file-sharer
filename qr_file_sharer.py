#!/usr/bin/env python3
"""
QR Code File Sharer
Generates a QR code that points to a local HTTP server sharing a given file.
Usage: python qr_file_sharer.py <datei-pfad> [port]
"""

from functools import partial
import sys
import socket
import webbrowser
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import quote, unquote

import qrcode



def get_local_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
    except Exception:
        ip = "127.0.0.1"
    finally:
        s.close()
    return ip


def generate_qr(data: str, output_path: str, file_name: str) -> str:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=10,
        border=4,
    )
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return str(out)


class FileHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, file_path, log_cb=None, **kwargs):
        self.shared_file = file_path
        self.log_cb = log_cb
        super().__init__(*args, directory=str(file_path.parent), **kwargs)

    def send_head(self):
        requested = unquote(self.path.partition("?")[0])
        if requested != "/" + self.shared_file.name or not self.shared_file.is_file():
            self.send_error(404)
            return None
        return super().send_head()

    def translate_path(self, path):
        return str(self.shared_file)

    def list_directory(self, path):
        self.send_error(404)
        return None

    def log_message(self, fmt, *args):
        if self.log_cb:
            self.log_cb(f"{self.client_address[0]}  {fmt % args}")
        else:
            super().log_message(fmt, *args)


def main():
    if len(sys.argv) < 2:
        print("Usage: python qr_file_sharer.py <datei-pfad> [port]")
        sys.exit(1)

    file_path = Path(sys.argv[1]).resolve()
    if not file_path.is_file():
        print(f"Fehler: Datei nicht gefunden: {file_path}")
        sys.exit(1)

    try:
        port = int(sys.argv[2]) if len(sys.argv) > 2 else 0
        if not 0 <= port <= 65535:
            raise ValueError
    except ValueError:
        sys.exit("Ungültiger Port. Erlaubt sind 0 bis 65535.")

    serve_dir = file_path.parent
    file_name = file_path.name
    file_stem = file_path.stem

    try:
        server = ThreadingHTTPServer(("0.0.0.0", port), partial(FileHandler, file_path=file_path))
    except OSError as exc:
        sys.exit(f"Server konnte nicht starten: {exc}")
    actual_port = server.server_port
    ip = get_local_ip()
    url = f"http://{ip}:{actual_port}/{quote(file_name)}"

    qr_path = generate_qr(url, str(serve_dir / f"{file_stem}_qr.png"), file_name)

    print(f"\n  Datei:     {file_name}")
    print(f"  Größe:     {file_path.stat().st_size / 1024 / 1024:.1f} MB")
    print(f"  URL:       {url}")
    print(f"  QR-Code:   {qr_path}")
    print(f"\n  Server läuft auf Port {actual_port}")
    print("  Beenden mit Strg+C\n")

    try:
        webbrowser.open(Path(qr_path).as_uri())
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  Server gestoppt.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
