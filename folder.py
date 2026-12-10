from pathlib import Path

BASE_DIR = Path("frontend")

FILES = {
    "src/App.jsx": "// Main React App component\n",
    "src/main.jsx": "// React DOM entry point\n",
    "src/index.css": "/* Global styles */\n",
    "index.html": "<!-- Vite HTML entry point -->\n",
    "package.json": "{\n  \"name\": \"frontend\",\n  \"private\": true,\n  \"version\": \"0.0.0\",\n  \"type\": \"module\"\n}\n",
    "vite.config.js": "// Vite configuration\n",
    "nginx.conf": "# Nginx configuration for serving the React build\n",
    ".dockerignore": "node_modules\ndist\n.git\n",
    "Dockerfile": "# Multi-stage Dockerfile for React + Nginx\n",
}


def create_structure() -> None:
    for relative_path, content in FILES.items():
        file_path = BASE_DIR / relative_path
        file_path.parent.mkdir(parents=True, exist_ok=True)

        if not file_path.exists():
            file_path.write_text(content, encoding="utf-8")
            print(f"Created: {file_path}")
        else:
            print(f"Skipped (already exists): {file_path}")


if __name__ == "__main__":
    create_structure()