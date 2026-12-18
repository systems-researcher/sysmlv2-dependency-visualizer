#!/usr/bin/env sh
# Copyright (c) 2026 Systems Researcher. See LICENSE.
# SPDX-License-Identifier: MIT
# Thin wrapper: the installer is install.py.
exec python3 "$(dirname "$0")/install.py" "$@"
