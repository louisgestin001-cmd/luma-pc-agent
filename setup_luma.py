from pathlib import Path
import os
import sys
ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "src"))
from luma_agent.setup_wizard import main
if __name__ == "__main__":
    main()
