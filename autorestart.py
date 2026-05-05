#!/usr/bin/env python3
"""
Auto-restart script for SAR Monitor.
Keeps the monitor running even if it crashes.
"""

import subprocess
import sys
import time
import os

SCRIPT_PATH = "/workspace/project/sar_monitor_standalone.py"
LOG_FILE = "/workspace/project/sar_monitor.log"
MAX_RESTARTS = 10  # Max restarts per hour to avoid infinite loops

def main():
    """Keep the monitor running."""
    print("🔄 SAR Monitor Auto-Restart Started")
    print(f"Monitoring: {SCRIPT_PATH}")
    
    restarts = 0
    running = False
    
    # Start initial process
    start_monitor()
    restarts += 1
    
    while True:
        time.sleep(60)  # Check every minute
        
        # Check if process is still running
        result = subprocess.run(["pgrep", "-f", "sar_monitor_standalone"], 
                            capture_output=True)
        
        if result.returncode != 0:
            # Process not running
            print(f"⚠️ Monitor stopped! Restarting... (restarts: {restarts})")
            
            if restarts >= MAX_RESTARTS:
                print("❌ Too many restarts, waiting 5 minutes...")
                time.sleep(300)
                restarts = 0
            else:
                start_monitor()
                restarts += 1
        else:
            # Still running
            if not running:
                print("✅ Monitor is running")
                running = True

def start_monitor():
    """Start the monitor process."""
    log = open(LOG_FILE, "a")
    subprocess.Popen([sys.executable, SCRIPT_PATH], 
                 stdout=log, stderr=subprocess.STDOUT)
    print(f"📤 Started monitor at {time.strftime('%Y-%m-%d %H:%M:%S')}")

if __name__ == "__main__":
    main()