import os
from pathlib import Path

# Define the complete project structure
PROJECT_STRUCTURE = {
    "src": {
        "__init__.py": "",
        "core": {
            "__init__.py": "",
            "config.py": "",
            "database.py": "",
            "qdrant_client.py": "",
            "models.py": "",
        },
        "modules": {
            "__init__.py": "",
            "text_extraction": {
                "__init__.py": "",
                "extractor.py": "",
                "parsers.py": "",
            },
            "llm_tagging": {
                "__init__.py": "",
                "tagger.py": "",
                "prompts.py": "",
                "llm_client.py": "",
            },
            "chunking": {
                "__init__.py": "",
                "chunker.py": "",
                "strategies.py": "",
            },
            "vectorization": {
                "__init__.py": "",
                "embedder.py": "",
                "embedding_client.py": "",
            },
            "filtering": {
                "__init__.py": "",
                "filter.py": "",
                "query_builder.py": "",
            },
            "similarity": {
                "__init__.py": "",
                "comparator.py": "",
                "linking.py": "",
            },
        },
        "workflows": {
            "__init__.py": "",
            "document_flow.py": "",
            "tasks.py": "",
        },
        "api": {
            "__init__.py": "",
            "main.py": "",
            "routes": {
                "__init__.py": "",
                "upload.py": "",
                "documents.py": "",
                "status.py": "",
            },
            "schemas": {
                "__init__.py": "",
                "requests.py": "",
            },
        },
        "utils": {
            "__init__.py": "",
            "logger.py": "",
            "file_handler.py": "",
            "validators.py": "",
        },
    },
    "tests": {
        "__init__.py": "",
        "test_text_extraction.py": "",
        "test_llm_tagging.py": "",
        "test_chunking.py": "",
        "test_vectorization.py": "",
        "test_filtering.py": "",
        "test_similarity.py": "",
    },
    "config": {
        ".env.example": "",
        "logging.yaml": "",
    },
    "storage": {
        "uploads": {},
    },
}


def create_structure(base_path: Path, structure: dict):
    """
    Recursively create directories and files from the structure dictionary.
    
    Args:
        base_path: Base directory path
        structure: Dictionary representing folder/file structure
    """
    for name, content in structure.items():
        path = base_path / name
        
        if isinstance(content, dict):
            # It's a directory
            path.mkdir(parents=True, exist_ok=True)
            print(f"✓ Created directory: {path}")
            
            # Recursively create subdirectories and files
            create_structure(path, content)
        else:
            # It's a file
            if not path.exists():
                path.touch()
                print(f"✓ Created file: {path}")
            else:
                print(f"⊘ File already exists: {path}")


def create_additional_files(base_path: Path):
    """Create additional configuration files."""
    
    files = {
        "requirements.txt": "",
        "docker-compose.yml": "",
        ".gitignore": "",
        "README.md": "",
    }
    
    for filename, content in files.items():
        file_path = base_path / filename
        if not file_path.exists():
            file_path.touch()
            print(f"✓ Created file: {file_path}")
        else:
            print(f"⊘ File already exists: {file_path}")


def main():
    """Main function to set up the project structure."""
    
    # Get the current directory (where script is run)
    base_path = Path.cwd()
    
    print("=" * 60)
    print("Document Tagging System - Project Structure Setup")
    print("=" * 60)
    print(f"\nBase directory: {base_path}\n")
    
    # Create the main project structure
    print("Creating project structure...\n")
    create_structure(base_path, PROJECT_STRUCTURE)
    
    print("\nCreating additional configuration files...\n")
    create_additional_files(base_path)
    
    print("\n" + "=" * 60)
    print("✓ Project structure created successfully!")
    print("=" * 60)
    print("\nNext steps:")
    print("1. Move your existing code into the appropriate directories")
    print("2. Update requirements.txt with your dependencies")
    print("3. Configure .env file based on .env.example")
    print("4. Start developing! 🚀")


if __name__ == "__main__":
    main()