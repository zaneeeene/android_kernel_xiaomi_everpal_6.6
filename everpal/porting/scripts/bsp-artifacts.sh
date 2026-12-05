#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Vendor Kbuild can emit external artifacts under O= or in the source checkout.
bsp_artifact() {
    local source_tree=${1:?source tree required}
    local output_tree=${2:?output tree required}
    local relative=${3:?relative artifact path required}
    local output="$output_tree/$relative" source="$source_tree/$relative"
    if [[ -f $output && -s $output ]]; then
        if [[ -f $source && -s $source ]] && ! cmp -s "$output" "$source"; then
            printf 'Conflicting BSP artifacts: %s and %s\n' "$output" "$source" >&2
            return 1
        fi
        printf '%s\n' "$output"
    elif [[ -f $source && -s $source ]]; then
        printf '%s\n' "$source"
    else
        printf 'Missing nonempty BSP artifact: %s (output or source tree)\n' "$relative" >&2
        return 1
    fi
}
