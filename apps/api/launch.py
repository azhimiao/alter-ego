"""Run one private API + Next.js static export. Use --managed from ALTER EGO.exe."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import socket
import sys
import threading
import time
import webbrowser

APP = Path(__file__).resolve().parent
ROOT = APP.parents[1]
sys.path.insert(0, str(APP))
sys.dont_write_bytecode=True
# Standalone build uses a local CPU runtime, independent of developer settings.
for key in ("CUDA_PATH", "HIP_PATH", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING"):
    os.environ.pop(key, None)
os.environ["LANGSMITH_TRACING"]="false"
for var in ("OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","OMP_NUM_THREADS","NUMEXPR_NUM_THREADS"):
    os.environ[var] = "1"
for stream in (sys.stdout,sys.stderr):
    if stream: stream.reconfigure(encoding="utf-8",errors="replace")
import uvicorn
from app.main import app_factory

def bind(preferred:int)->socket.socket:
    for candidate in (preferred,0):
        sock=socket.socket()
        try:
            if hasattr(socket,"SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            sock.bind(("127.0.0.1",candidate))
            return sock
        except OSError:
            sock.close()
    raise OSError("无法在本机启动服务，请检查本机网络设置。")

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--managed",action="store_true")
    ap.add_argument("--no-browser",action="store_true")
    ap.add_argument("--port",type=int,default=17837)
    ap.add_argument("--static",type=Path,default=ROOT/"apps"/"web"/"out")
    args=ap.parse_args()
    if not (args.static/"index.html").is_file():
        raise FileNotFoundError("没有找到前端构建，请完整解压后启动，或先运行 npm run build。")
    app=app_factory(static=args.static)
    config=uvicorn.Config(app,host="127.0.0.1",access_log=False,log_level="warning",server_header=False,
                          proxy_headers=False,ws="none",timeout_graceful_shutdown=20)
    server=uvicorn.Server(config)
    with bind(args.port) as sock:
        address=f"http://127.0.0.1:{sock.getsockname()[1]}"
        def show():
            link=address+"/#start="+app.state.tickets.issue()
            if args.managed:
                print("READY "+link,flush=True)
            elif args.no_browser:
                print("READY "+link,flush=True)
            else:
                print("ALTER EGO 本机服务已启动，停止服务请按 Ctrl+C。",flush=True)
                if not webbrowser.open(link):
                    print("请在本机浏览器中打开 "+link,flush=True)
        def controller():
            while not server.started:
                if server.should_exit: return
                time.sleep(.08)
            if not args.managed:
                show()
                return
            try:
                show()
                for line in sys.stdin:
                    command=line.strip().upper()
                    if command=="OPEN": show()
                    if command=="STOP": break
            except (OSError, ValueError):
                pass
            finally:
                server.should_exit=True
        threading.Thread(target=controller,daemon=True).start()
        server.run(sockets=[sock])

if __name__=="__main__":
    main()
