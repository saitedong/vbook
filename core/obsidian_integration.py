"""
Obsidian vault integration module
Handles copying MD files to Obsidian vault
"""

import os
import shutil
from typing import List, Optional, Dict
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()


def get_obsidian_vault_path() -> Optional[str]:
    """Get Obsidian vault path from environment variable"""
    import os
    return os.getenv('OBSIDIAN_VAULT_PATH')


def get_obsidian_folder() -> str:
    """Get Obsidian folder name from environment variable"""
    return os.getenv('OBSIDIAN_FOLDER_NAME', 'VBook')


def validate_obsidian_config() -> Dict:
    """
    Validate Obsidian configuration

    Returns:
        Dictionary with validation results
    """
    vault_path = get_obsidian_vault_path()

    if not vault_path:
        return {
            'valid': False,
            'message': 'OBSIDIAN_VAULT_PATH not configured in .env file',
            'vault_path': None,
            'folder': get_obsidian_folder()
        }

    if not os.path.exists(vault_path):
        return {
            'valid': False,
            'message': f'Obsidian vault path does not exist: {vault_path}',
            'vault_path': vault_path,
            'folder': get_obsidian_folder()
        }

    folder = get_obsidian_folder()
    target_dir = os.path.join(vault_path, folder)

    return {
        'valid': True,
        'message': f'Obsidian configuration valid. Files will be saved to: {target_dir}',
        'vault_path': vault_path,
        'folder': folder,
        'target_dir': target_dir
    }


def send_to_obsidian(md_file_paths: List[str], vault_path: str = None) -> dict:
    """
    Copy MD files to Obsidian vault

    Args:
        md_file_paths: List of MD file paths to copy
        vault_path: Optional vault path (uses env var if not provided)

    Returns:
        Dictionary with results: {'success': int, 'failed': int, 'paths': list}
    """
    if not vault_path:
        vault_path = get_obsidian_vault_path()

    if not vault_path or not os.path.exists(vault_path):
        return {
            'success': 0,
            'failed': len(md_file_paths),
            'paths': [],
            'error': 'Obsidian vault path not found or invalid',
            'vault_path': vault_path
        }

    folder_name = get_obsidian_folder()
    target_dir = os.path.join(vault_path, folder_name)
    os.makedirs(target_dir, exist_ok=True)

    results = {'success': 0, 'failed': 0, 'paths': []}

    for md_file in md_file_paths:
        try:
            if os.path.exists(md_file):
                filename = os.path.basename(md_file)
                target_path = os.path.join(target_dir, filename)

                # Handle duplicates by adding counter
                counter = 1
                base_name, ext = os.path.splitext(filename)
                while os.path.exists(target_path):
                    target_path = os.path.join(target_dir, f"{base_name}_{counter}{ext}")
                    counter += 1

                shutil.copy2(md_file, target_path)
                results['success'] += 1
                results['paths'].append(target_path)
                print(f"  ✓ Copied to Obsidian: {filename}")
            else:
                print(f"  ⚠ File not found: {md_file}")
                results['failed'] += 1
        except Exception as e:
            print(f"  ⚠ Failed to copy {os.path.basename(md_file)} to Obsidian: {e}")
            results['failed'] += 1

    return results


def send_article_to_obsidian(article_data: Dict, vault_path: str = None) -> Optional[str]:
    """
    Generate MD file from article data and send to Obsidian

    Args:
        article_data: Article dictionary (same format as used in md_generator)
        vault_path: Optional vault path

    Returns:
        Path to file in Obsidian vault, or None if failed
    """
    from core.md_generator import create_md_file

    # Create temporary MD file
    import tempfile
    temp_dir = tempfile.mkdtemp()

    try:
        # Create MD file
        md_file = create_md_file(article_data, temp_dir)

        # Send to Obsidian
        result = send_to_obsidian([md_file], vault_path)

        # Clean up temporary file
        try:
            os.remove(md_file)
        except:
            pass

        if result['success'] > 0 and result['paths']:
            return result['paths'][0]
        else:
            return None

    except Exception as e:
        print(f"Failed to send article to Obsidian: {e}")
        return None
    finally:
        # Clean up temp directory
        try:
            shutil.rmtree(temp_dir, ignore_errors=True)
        except:
            pass