"""
Entry point for running KGZ-POS locally or as a bundled executable.
It sets a safe working directory and opens the browser automatically.
"""
import os, sys, threading, webbrowser

def _set_cwd():
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.abspath(os.path.dirname(__file__))
    os.chdir(base)

def _open_browser():
    try:
        import webbrowser
        webbrowser.open("http://127.0.0.1:5000/")
    except Exception:
        pass

def main():
    _set_cwd()
    from app import create_app
    app = create_app()
    # Launch a normal browser unless the dedicated kiosk launcher handles it.
    if os.environ.get("POS_KIOSK_MODE") != "1":
        import threading, webbrowser
        threading.Timer(1.0, _open_browser).start()
    app.run(host="127.0.0.1", port=5000, debug=False)

if __name__ == "__main__":
    main()
