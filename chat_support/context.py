import json

def save_messages(messages, filename):
    try:
        with open(filename, 'w') as f:
            json.dump(messages, f)
        print(f"[saved context to {filename}]")
    except Exception as e:
        print(f"[error saving to {filename}: {e}]")

def load_messages(filename):
    try:
        with open(filename, 'r') as f:
            messages = json.load(f)
        print(f"[loaded context from {filename} ({len(messages)} messages)]")
        return messages
    except Exception as e:
        print(f"[error loading from {filename}: {e}]")
        return None
