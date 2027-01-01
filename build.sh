#!/bin/bash
set -euo pipefail
root=$PWD
prefix=$RUNNER_TEMP/pinned
mkdir -p "$prefix" kit/{sample,real}
while read -r digest url; do
    curl --proto '=https' --proto-redir '=https' -fsSL "$url" -o tool.tar.xz
    echo "$digest  tool.tar.xz" | shasum -a 256 -c -
    mkdir unpack
    tar -xJf tool.tar.xz -C unpack --strip-components=1
    if [[ $url == *llvm-mingw* ]]; then
        mv unpack "$prefix/mingw"
    else
        bash unpack/install.sh --prefix="$prefix" --disable-ldconfig
        rm -rf unpack
    fi
done < tools.lock
export PATH="$prefix/bin:$prefix/mingw/bin:$PATH"
export CARGO_TARGET_X86_64_PC_WINDOWS_GNULLVM_LINKER=x86_64-w64-mingw32-clang
export CARGO_TARGET_X86_64_PC_WINDOWS_GNULLVM_RUSTFLAGS='-C target-feature=+crt-static'
target=x86_64-pc-windows-gnullvm
echo '56265e1b708ae01adcd6577cee6fa6ed2ae71acb0fa2890e9a4bcb36f0f45769  game/Tools/Updater/release.pub' | shasum -a 256 -c -
export FEED_URL=https://dl.playheliopause.com PUBLIC_KEY="$(paste -sd ' ' game/Tools/Updater/release.pub)"
if [[ -n "${PART:-}" ]]; then
    # One part of the launcher's own tests. They open windows and listen to clicks, so inside a part one after the other.
    cd "$root/game/Tools/Updater"
    slow=(shelf starter storm update)
    if [[ $PART != rest ]]; then
        cargo test --locked --features publish,sample --test "$PART" -- --test-threads=1
        exit
    fi
    cargo test --locked --features publish,sample --lib --bins -- --test-threads=1
    for file in tests/*.rs; do
        name=$(basename "$file" .rs)
        if [[ " ${slow[*]} " != *" $name "* ]]; then cargo test --locked --features publish,sample --test "$name" -- --test-threads=1; fi
    done
    exit
fi
for tree in old game; do
    cd "$root/$tree/Tools/Updater"
    cmp release.pub "$root/game/Tools/Updater/release.pub"
    cargo build --locked --release --bin Heliopause --features sample --target "$target"
    cp "target/$target/release/Heliopause.exe" "$root/$tree.exe"
done
SOURCE_DATE_EPOCH=${MADE:?} cargo build --locked --release --bin Heliopause --target "$target"
cargo build --locked --release --features publish --bin publish
publish=$PWD/target/release/publish
mv "$root/old.exe" "$root/kit/Heliopause.exe"
pair=$("$publish" new-key)
printf '%s\n' "$pair" | tail -1 > "$root/kit/release.pub"
mkdir -p "$root/fixture/Trial_Data"
echo fixture > "$root/fixture/Trial.exe"
printf '%s\n' "$NUMBER" '- Trial' > "$root/changes"
for kind in sample real; do
    exe="$root/game.exe"
    if [[ $kind == real ]]; then exe="target/$target/release/Heliopause.exe"; fi
    printf '%s\n' "$pair" | "$publish" feed --sample yes --changes "$root/changes" --windows "$root/fixture" --build "$NUMBER" \
        --out "$root/kit/$kind" --launcher-windows "$exe"
    cmp "$exe" "$root/kit/$kind/HeliopauseSetup.exe"
done
