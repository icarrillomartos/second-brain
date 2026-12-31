"""Current 5.4 observations; old release evidence cannot unlock this gate."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from second_brain.release_evidence import check_next54

if __name__ == "__main__":
    result = check_next54(Path(__file__).resolve().parents[1])
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result["passed"] else 1)
