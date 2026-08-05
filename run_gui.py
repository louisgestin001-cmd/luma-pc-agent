from __future__ import annotations

from pathlib import Path
import os
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))


def main():
    delay = os.environ.pop("LUMA_RESTART_DELAY", "")
    if delay:
        try:
            time.sleep(max(0.0, min(5.0, float(delay))))
        except ValueError:
            pass
    import tkinter as tk
    from tkinter import messagebox
    from luma_agent.single_instance import SingleInstance

    instance = SingleInstance()
    if not instance.owner:
        return
    try:
        if not (ROOT / "config.toml").exists():
            from luma_agent.setup_wizard import SetupWizard
            setup_root = tk.Tk()
            SetupWizard(setup_root, str(ROOT / "config.toml"))
            setup_root.mainloop()
        from luma_agent.gui import LumaGUI
        root = tk.Tk()
        app = LumaGUI(root, str(ROOT / "config.toml"), single_instance=instance)
        instance.start(lambda: root.after(0, app.show_window))
        root.mainloop()
    except Exception as exc:
        (ROOT / "data").mkdir(exist_ok=True)
        log = ROOT / "data" / "crash.log"
        log.write_text(traceback.format_exc(), encoding="utf-8")
        try:
            messagebox.showerror("Luma — erreur", f"Luma n'a pas pu démarrer.\n\n{exc}\n\nDétails: {log}")
        except Exception:
            print(traceback.format_exc())
        raise
    finally:
        instance.close()


if __name__ == "__main__":
    main()
