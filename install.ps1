# Copyright (c) 2026 Systems Researcher. See LICENSE.
# SPDX-License-Identifier: MIT
# Thin wrapper: the installer is install.py.
$py = if (Get-Command python -ErrorAction SilentlyContinue) { "python" } else { "py" }
& $py (Join-Path $PSScriptRoot "install.py") @args
exit $LASTEXITCODE
