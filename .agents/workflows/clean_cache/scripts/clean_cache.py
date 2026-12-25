import os
import shutil
import stat
import sys

sys.dont_write_bytecode = True


def on_rm_error(func, path, exc_info):
    """Force remove read-only attribute on Windows and retry removal."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except Exception:
        pass


def _find_repo_root():
    cur = os.path.dirname(os.path.abspath(__file__))
    while True:
        if os.path.isdir(os.path.join(cur, '.git')) or os.path.isdir(os.path.join(cur, '.agents')):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return os.getcwd()
        cur = parent


def clean_cache(repo_root=None):
    """
    Recursively finds and deletes all __pycache__ folders and compiled
    bytecode files (.pyc, .pyo) from the repository.
    """
    if repo_root is None:
        repo_root = _find_repo_root()

    print(f"[*] Scanning for cache files in: {repo_root}")
    deleted_dirs = 0
    deleted_files = 0

    for dirpath, dirnames, filenames in os.walk(repo_root, topdown=False):
        for d in dirnames:
            if d == "__pycache__":
                target_dir = os.path.join(dirpath, d)
                try:
                    shutil.rmtree(target_dir, onerror=on_rm_error)
                    print(f"  [+] Removed directory: {target_dir}")
                    deleted_dirs += 1
                except Exception as e:
                    print(f"  [-] Failed to remove directory {target_dir}: {e}")

        for f in filenames:
            if f.endswith(('.pyc', '.pyo')):
                target_file = os.path.join(dirpath, f)
                try:
                    os.chmod(target_file, stat.S_IWRITE)
                    os.remove(target_file)
                    print(f"  [+] Removed bytecode: {target_file}")
                    deleted_files += 1
                except Exception as e:
                    print(f"  [-] Failed to remove file {target_file}: {e}")

    print(f"\n[+] Cleanup finished: {deleted_dirs} __pycache__ directory(ies) and {deleted_files} bytecode file(s) removed.")
    return deleted_dirs, deleted_files


if __name__ == "__main__":
    clean_cache()
