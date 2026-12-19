"""Check the project tree for unwanted artifacts and invalid text."""

import os


def scan_tree(root):
    def visit(relative):
        path = os.path.join(root, relative)
        if os.path.islink(path):
            return 'symlink: ' + relative.replace(os.sep, '/')
        if os.path.basename(path) == '.git':
            return None
        if os.path.isdir(path):
            if os.path.basename(path) == '__pycache__':
                return 'pycache: ' + relative.replace(os.sep, '/')
            for name in sorted(os.listdir(path)):
                problem = visit(os.path.join(relative, name))
                if problem:
                    return problem
        else:
            with open(path, 'rb') as source:
                data = source.read()
            name = relative.replace(os.sep, '/')
            if b'\x00' in data:
                return 'nul: ' + name
            try:
                data.decode('utf-8')
            except UnicodeDecodeError:
                return 'utf8: ' + name
        return None

    for name in sorted(os.listdir(root)):
        problem = visit(name)
        if problem:
            return problem
    return None
