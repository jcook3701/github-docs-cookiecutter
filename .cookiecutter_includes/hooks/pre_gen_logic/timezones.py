# pre_gen_logic/timezones.py for cookiecutter-cookiecutter
#
# SPDX-FileCopyrightText: Copyright (c) 2025-2026, Jared W. Cook
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

import json
import zoneinfo
from pathlib import Path

# 1. Filter and Sort the zones (using the previous filter logic)
filtered_zones = [
    tz
    for tz in zoneinfo.available_timezones()
    if "/" in tz and not tz.startswith(("Etc/", "SystemV/", "US/"))
]

all_timezones = sorted(filtered_zones)

# 2. Reorder the list to prioritize "America/Los_Angeles"
preferred_zone = "America/Los_Angeles"

if preferred_zone in all_timezones:
    # Remove it from its sorted place
    all_timezones.remove(preferred_zone)
    # Insert it at the very beginning (index 0)
    all_timezones.insert(0, preferred_zone)

# 3. Load existing config and update
config_path = Path("cookiecutter.json")
data = json.loads(config_path.read_text())

# Update the 'timezone' key with the reordered list
data["timezone"] = all_timezones

# Write back to the temporary cookiecutter.json
config_path.write_text(json.dumps(data, indent=4))
