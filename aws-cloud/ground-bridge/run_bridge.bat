@echo off
REM Falco UDP bridge. Laptop NIC must be 192.168.1.1/24 on the link to the board.
cd /d %~dp0
python falco_udp_bridge.py %*
