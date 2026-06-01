import os
import shutil
from git import Repo

def clone_repo(repo_url: str, target_dir: str = "./repo_cache") -> str:
    """
    Clone a GitHub repo to local disk.
    If already cloned, pulls latest changes.
    Returns path to cloned repo.
    """
    repo_name = repo_url.rstrip("/").split("/")[-1].replace(".git", "")
    clone_path = os.path.join(target_dir, repo_name)

    if os.path.exists(clone_path):
        print(f"[cloner] Repo already exists at {clone_path}, pulling latest...")
        repo = Repo(clone_path)
        repo.remotes.origin.pull()
    else:
        print(f"[cloner] Cloning {repo_url} → {clone_path}")
        os.makedirs(target_dir, exist_ok=True)
        Repo.clone_from(repo_url, clone_path, depth=1)

    print(f"[cloner] Done. Repo at: {clone_path}")
    return clone_path
