import subprocess
import sys

def install_playwright_browsers() -> None:
    # This is the reliable way under uv --script as well:
    # it runs inside the interpreter that has playwright installed.
    subprocess.check_call([sys.executable, "-m", "playwright", "install"])