import os
import shutil
import pandas as pd
import re
import html
import quopri
import unicodedata
from bs4 import BeautifulSoup

# === Constants ===
DIRTY_FOLDER = "PlaceDirtyHTMLCsvInHere"
CLEANED_FOLDER = "ResultsCleaned"

# === Custom Replacement Logic ===
def apply_custom_replacements(text):
    if not isinstance(text, str):
        return text

    # print("RAW INPUT:", repr(text))

    try:
        # Decode quoted-printable encoding (e.g. =E2=80=99 → ’)
        text = quopri.decodestring(text).decode("utf-8", errors="replace")
    except Exception:
        pass
    
    # Decode quoted-printable artifacts
    try:
        text = quopri.decodestring(text).decode("utf-8", errors="replace")
    except Exception:
        pass

    # Remove lingering equals signs and soft line breaks
    text = re.sub(r"^=\s*", "", text)
    text = text.replace("=\n", "")

    # Fix common misencoded characters using regex
    text = re.sub(r"â€™", "’", text)  # right single quote
    text = re.sub(r"â€œ", "“", text)  # left double quote
    text = re.sub(r"â€ ", "”", text)  # right double quote
    text = re.sub(r"â€“", "-", text)  # en-dash
    text = re.sub(r"â€”", "—", text)  # em-dash
    text = re.sub(r"â€¦", "…", text)  # ellipsis
    text = re.sub(r"â€˜", "‘", text)  # left single quote
    text = re.sub(r"Â ", " ", text)  # non-breaking space
    text = re.sub(r"Ã©", "é", text)  # accented e
    text = re.sub(r"�", "", text)    # unknown character
    text = re.sub(r"\s*!\[EXT\]:\s*", "", text)  # Outlook external tag

    # Remove bracketed URLs like [https://...]
    text = re.sub(r"\[\s*https?://[^\]]+\s*\]", "", text)

    # Collapse spaces and tabs, preserve newlines
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n[ \t]+", "\n", text)

    # Add newline before 'From:' regardless of position
    text = re.sub(r"(?<!\n)(From:)", r"\n\1", text)

    # Normalize Unicode
    text = unicodedata.normalize("NFKC", text)

    # print("HTML CLEANED:", repr(text))

    return text.strip()

# === HTML Cleaning Function (Preserves <...> and restores newlines) ===
def clean_html_preserving_tags(text):
    """Cleans HTML while preserving angle-bracketed content and restoring meaningful line breaks."""
    if not isinstance(text, str):
        return text

    # Step 1: Normalize HTML-style line breaks to real newlines
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</p>", "\n", text)
    text = text.replace("&#10;", "\n")

    # Step 2: Protect angle-bracketed content
    protected = re.findall(r"<[^<>]+>", text)
    placeholder = "[[PROTECTED]]"
    text_protected = re.sub(r"<[^<>]+>", placeholder, text)

    # Step 3: Use BeautifulSoup to remove unwanted tags
    soup = BeautifulSoup(text_protected, "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    cleaned = soup.decode_contents()
    cleaned = html.unescape(cleaned)

    # Step 4: Restore protected content
    for item in protected:
        cleaned = cleaned.replace(placeholder, item, 1)

    # Step 5: Normalize line breaks and trim whitespace
    lines = cleaned.splitlines()
    processed_lines = []
    for line in lines:
        line = re.sub(r"[ \t]+$", "", line)
        if line.strip():
            processed_lines.append(line)

    return "\n".join(processed_lines)

# === Directory Utilities ===
def get_current_path():
    return os.getcwd()

def validate_directories(base_path):
    dirty_path = os.path.join(base_path, DIRTY_FOLDER)
    cleaned_path = os.path.join(base_path, CLEANED_FOLDER)

    if not os.path.isdir(dirty_path):
        raise FileNotFoundError(f"Required folder '{DIRTY_FOLDER}' not found in {base_path}")

    if os.path.exists(cleaned_path):
        shutil.rmtree(cleaned_path)
        print(f"Deleted existing folder: {CLEANED_FOLDER}")

    os.makedirs(cleaned_path)
    print(f"Created folder: {CLEANED_FOLDER}")

    return dirty_path, cleaned_path

def warn_if_non_csv_files(folder_path):
    files = os.listdir(folder_path)
    csv_files = [f for f in files if f.lower().endswith(".csv")]
    non_csv_files = [f for f in files if not f.lower().endswith(".csv")]

    if non_csv_files and csv_files:
        print("\n⚠️ Warning: The following files are not CSV and will be ignored:")
        for f in non_csv_files:
            print(f"  - {f}")
        input("\nOnly CSV files will be cleaned. Press ENTER to continue...")

# === Cleaning Routine ===
def clean_html_from_csv(input_file, output_file):
    try:
        # Try reading the CSV with UTF-8 encoding
        try:
            df = pd.read_csv(input_file, dtype=str, keep_default_na=False, encoding="utf-8")
            encoding_used = "utf-8"
        except UnicodeDecodeError:
            # Fallback to Windows-1252 if UTF-8 fails
            df = pd.read_csv(input_file, dtype=str, keep_default_na=False, encoding="windows-1252")
            encoding_used = "windows-1252"

        print(f"  {os.path.basename(input_file)} → loaded with {encoding_used}")

        df_cleaned = pd.DataFrame()

        # Clean each column individually
        for col in df.columns:
            df_cleaned[col] = df[col].map(lambda x: apply_custom_replacements(clean_html_preserving_tags(x)))

        # Restore numeric columns
        for col in df.columns:
            if pd.api.types.is_numeric_dtype(df[col]):
                df_cleaned[col] = pd.to_numeric(df_cleaned[col], errors="coerce")

        # Restore datetime columns
        for col in df.columns:
            if pd.api.types.is_datetime64_any_dtype(df[col]):
                df_cleaned[col] = pd.to_datetime(df_cleaned[col], errors="coerce")

        # Export cleaned CSV with UTF-8 BOM for Excel compatibility
        df_cleaned.to_csv(output_file, index=False, encoding="utf-8-sig")

    except Exception as e:
        print(f"❌ Error processing {os.path.basename(input_file)}: {e}")

def validate_directories(base_path):
    dirty_path = os.path.join(base_path, DIRTY_FOLDER)
    cleaned_path = os.path.join(base_path, CLEANED_FOLDER)

    if not os.path.isdir(dirty_path):
        raise FileNotFoundError(f"Required folder '{DIRTY_FOLDER}' not found in {base_path}")

    if os.path.exists(cleaned_path):
        try:
            shutil.rmtree(cleaned_path)
            print(f"Deleted existing folder: {CLEANED_FOLDER}")
        except PermissionError:
            print(f"⚠️ Could not delete '{CLEANED_FOLDER}' — access denied. Please close any open files and try again.")
            return None, None

    os.makedirs(cleaned_path)
    print(f"Created folder: {CLEANED_FOLDER}")

    return dirty_path, cleaned_path

# === Main Routine ===
def main():
    base_path = get_current_path()
    dirty_path, cleaned_path = validate_directories(base_path)
    if not dirty_path or not cleaned_path:
        return  # Exit early if folder couldn't be reset

    warn_if_non_csv_files(dirty_path)

    print(f"\n📂 Cleaning files from: {DIRTY_FOLDER}")
    for filename in os.listdir(dirty_path):
        if filename.lower().endswith(".csv"):
            input_file = os.path.join(dirty_path, filename)
            output_file = os.path.join(cleaned_path, filename)
            clean_html_from_csv(input_file, output_file)
            print(f"  {filename} → converted")

if __name__ == "__main__":
    main()