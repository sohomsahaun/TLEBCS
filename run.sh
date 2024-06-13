#!/bin/bash

# Get to a predictable directory, the directory of this script
cd "$(dirname "$0")"

[ -e environment ] && . ./environment

# Download files from root@64.227.109.116 via SSH SCP
# echo "Downloading files from root@64.227.109.116..."
# scp root@64.227.109.116:~/TLEBCS/data/db/{user.db} ./data/db/
# echo "All files downloaded successfully."

while true; do
    git pull
    poetry install
    FONTCONFIG_FILE=$PWD/extra/fonts.conf poetry run python -m tle

    (( $? != 42 )) && break

    echo '==================================================================='
    echo '=                       Restarting                                ='
    echo '==================================================================='
done
