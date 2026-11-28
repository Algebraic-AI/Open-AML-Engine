# ----------------------------------------------------------------------------
#
#        A L G E B R A I C   A I
#
# Copyright (C) 2026 Algebraic AI
# SPDX-License-Identifier: GPL-3.0-or-later
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
#
# ----------------------------------------------------------------------------

# Usage: bash make.sh [debug|release|fast]   (default: release)
MODE=${1:-release}
case $MODE in
    debug|release|fast)
        ;;
    *)
        echo "Unknown compilation mode: $MODE (use debug, release or fast)" >&2
        exit 1
        ;;
esac

# Build in aml_fast/ next to this script, from any working directory, and
# exit with make's status so a failed build is never reported as a success
if make -C "$(dirname "$0")/aml_fast" "$MODE"; then
    echo "Build succeeded ($MODE mode)"
else
    status=$?
    echo "Build FAILED ($MODE mode)" >&2
    exit $status
fi
