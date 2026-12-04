import subprocess

def pagedMan(topic,section, block=1, pagelen=200):
    output = subprocess.check_output(["man", section, topic]).decode("utf-8")
    lines = output.split("\n")
    # Calculate which lines belong to the requested block
    start = (block - 1) * pagelen
    end = block * pagelen
    block_lines = lines[start:end]
    # Join only the requested block
    block_text = "\n".join(block_lines)
    # Calculate total number of blocks
    total_blocks = (len(lines) + pagelen - 1) // pagelen
    return [block_text, block, total_blocks]
