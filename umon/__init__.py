"""umon - pluggable update monitoring.

Monitors (what to watch) produce Findings; the UpdateService stores them in
SQLite and hands pending items to a Notifier (how to tell the user).
"""
