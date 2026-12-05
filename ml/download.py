"""Download the authors' source files and verify their Git blob identifiers."""

from hashlib import sha1
from pathlib import Path
from urllib.request import urlopen

RAW = Path("data/raw")
SOURCES = {
    "rureviews.csv": (
        "https://raw.githubusercontent.com/sismetanin/rureviews/master/"
        "women-clothing-accessories.3-class.balanced.csv",
        "db9fbf29f256aadf3b80ed8c911541a8b867a2dc",
    ),
    "rusentitweet_train.csv": (
        "https://raw.githubusercontent.com/sismetanin/rusentitweet/main/rusentitweet_train.csv",
        "90a0d18da7269b000cfdd9a0b14818f06c526edd",
    ),
    "rusentitweet_test.csv": (
        "https://raw.githubusercontent.com/sismetanin/rusentitweet/main/rusentitweet_test.csv",
        "79c77e47cd34788c67169ad1b67bbce92dc91c93",
    ),
}


def verified(path: Path, expected: str) -> bytes:
    data = path.read_bytes()
    signature = sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
    if signature != expected:
        raise ValueError(f"{path}: идентификатор файла не совпадает с опубликованным.")
    return data


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for name, (url, signature) in SOURCES.items():
        path = RAW / name
        if not path.exists():
            temporary = path.with_suffix(".part")
            try:
                with urlopen(url, timeout=90) as response:
                    temporary.write_bytes(response.read())
                verified(temporary, signature)
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)
        verified(path, signature)
        print(f"Проверен {path}")


if __name__ == "__main__":
    main()
