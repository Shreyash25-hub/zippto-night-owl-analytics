@echo off
title Zippto Night Owl - Analytics Dashboard
cd /d "%~dp0"
echo Starting Zippto Night Owl Streamlit Dashboard...
streamlit run dashboard\app.py
pause
