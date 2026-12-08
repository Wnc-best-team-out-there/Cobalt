import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path


ProjectPath = Path(__file__).resolve().parent.parent
RequiredPackages = {
    "colorama": "colorama",
    "selenium": "selenium",
    "numpy": "numpy",
    "cv2": "opencv-python",
}
if str(ProjectPath) not in sys.path:
    sys.path.insert(0, str(ProjectPath))


def UseProjectInterpreter():
    if os.name == "nt":
        PythonPath = ProjectPath / ".venv" / "Scripts" / "python.exe"
    else:
        PythonPath = ProjectPath / ".venv" / "bin" / "python"
    if not PythonPath.is_file() or Path(sys.executable).resolve() == PythonPath.resolve():
        return
    os.execv(str(PythonPath), [str(PythonPath), str(Path(__file__).resolve()), *sys.argv[1:]])


def EnsureDependencies():
    MissingPackages = [
        Package for Module, Package in RequiredPackages.items()
        if importlib.util.find_spec(Module) is None
    ]
    if not MissingPackages:
        return
    Installer = shutil.which("uv")
    if Installer:
        Command = [Installer, "pip", "install", "--python", sys.executable, *MissingPackages]
    else:
        Command = [sys.executable, "-m", "pip", "install", *MissingPackages]
    try:
        subprocess.run(Command, check=True)
    except (OSError, subprocess.CalledProcessError) as Error:
        raise RuntimeError("Could not install required packages: {}".format(", ".join(MissingPackages))) from Error


def main():
    os.chdir(ProjectPath)
    UseProjectInterpreter()
    try:
        EnsureDependencies()
    except RuntimeError as Error:
        print("Startup dependency setup failed: {}".format(Error))
        return 1
    from colorama import Fore, Style, init
    init(autoreset=True)
    try:
        from bin.Engine.Utils.loader import loading_screen
        loading_screen(duration=2.0, wait_for_enter=False)
    except Exception as Error:
        print(Fore.YELLOW + "Cobalt splash could not be displayed: {}".format(Error) + Style.RESET_ALL)
    from bin.Engine.Utils.Core.WebsiteTestingMenu import WebsiteTestingMenu
    print(Fore.CYAN + Style.BRIGHT + "Cobalt Website Testing Manager" + Style.RESET_ALL)
    WebsiteTestingMenu().Run()


if __name__ == "__main__":
    sys.exit(main() or 0)
