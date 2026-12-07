@echo off
bcdedit /set {current} hypervisorschedulertype classic
bcdedit /enum {current} | findstr /i hypervisor
