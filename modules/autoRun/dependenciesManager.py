import os
import time
import importlib
import importlib.metadata
import re

def isInstalled(requirement):
    # requirements.txt lines are package names (e.g. opentelemetry-distro), which are
    # not always importable module names, so also look the package up by distribution name.
    name = re.split(r'[<>=!~\[;\s]', requirement.strip(), maxsplit=1)[0]
    try:
        importlib.import_module(name)
        return True
    except Exception:
        pass
    try:
        importlib.metadata.version(name)
        return True
    except Exception:
        return False

def check(requirementsFilePath, attempt=1, total_attempts=5, waitingTime=6):
    # requiremwentsFilePath = '/'.join(os.getcwd('').split('/'))
    missing_modules = []
    while attempt < total_attempts:
        attempt += 1
        
        with open(requirementsFilePath, 'r') as f:
            all_modules = [l.strip() for l in f.read().splitlines() if l.strip() and not l.strip().startswith('#')]
            
            for m in all_modules:
                print(f'Getting Ready, Just a Second..')
                if not isInstalled(m):
                    missing_modules.append(m)
                    
            for m in missing_modules:
                os.system(f'pip install {m}')
                
        if not missing_modules: break  
        missing_modules.clear()  
        check(requirementsFilePath)

home_path = os.getcwd() # it will return the home path of project becas its going to get imported their
check(home_path + '/requirements.txt')