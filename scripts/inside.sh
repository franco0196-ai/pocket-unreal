#!/bin/bash
# Runs inside Epic's image. Everything detailed goes to out/, which is locked before upload; the public log only gets short lines.
UE=/home/ue4/UnrealEngine; P=$UE/Engine/Plugins/MetaHuman; O=/work/out
{ cat $UE/Engine/Build/Build.version; ls $P; ls -la $P/MetaHumanCharacter $P/MetaHumanCharacter/Content; du -sh $P/MetaHumanCharacter/Content/* ; find $P -name '*.py'; find $P -name '*.dna' -size +0; } > $O/found.txt 2>&1
[ -d $P/MetaHumanCharacter ] && echo "MetaHuman plugin: yes" || echo "MetaHuman plugin: NO"
[ -d $P/MetaHumanCharacter/Content/Optional ] && echo "Core data: yes, $(du -sh $P/MetaHumanCharacter/Content/Optional | cut -f1)" || echo "Core data: NO"
ls $UE/Engine/Binaries/Linux/ | grep -c "" | sed 's/^/engine files: /'
apt-get update -qq >/dev/null 2>&1; DEBIAN_FRONTEND=noninteractive apt-get install -y -qq mesa-vulkan-drivers vulkan-tools libvulkan1 xvfb >/dev/null 2>&1
vulkaninfo --summary > $O/vulkan.txt 2>&1; nproc; free -g | sed -n 2p
B=$UE/Engine/Binaries/Linux; COMMON="-unattended -nosplash -NoSound -stdout -FullStdOutLogOutput"
# try <name> <seconds> <command...>: one way of starting Unreal, with its own folder of logs and files
try() {
  N=$1; T=$2; shift 2; mkdir -p $O/$N; chmod -R a+rwX $O/$N
  runuser -u ue4 -- env PERSON_OUT=$O/$N PRESETS="$PRESETS" PEOPLE="$PEOPLE" timeout -k 30 $T "$@" > $O/$N/unreal.log 2>&1; R=$?
  echo "== $N: ended with $R, crashes $(grep -cE 'Fatal error|Unhandled Exception|Caught signal' $O/$N/unreal.log)"; cat $O/$N/steps.txt 2>/dev/null
  rm -rf /work/project/Content
}
P=/work/project/Person.uproject; S=/work/scripts/person.py
export PRESETS=$UE/Engine/Plugins/MetaHuman/MetaHumanCharacter/Content/Optional/Presets
ls -la $PRESETS > $O/presets.txt
mkdir -p $O/headers; find $UE/Engine/Plugins/MetaHuman/MetaHumanCharacter/Source -name "*.h" | grep -E "MetaHumanCharacter(EditorSubsystem|Export.*|)\.h$|Texture" | xargs -I{} cp {} $O/headers/
MEN="Bo Bruce Cameron Dominic Isaiah Jorge Kelvin Lorenzo Mateo Mikel Orlando Victor"
export PEOPLE=
try extras 1800 $B/UnrealEditor-Cmd $P -nullrhi $COMMON -ExecCmds="py $S"
# Two people for every start of Unreal, because it never gives the memory back
W=$(for f in $PRESETS/*.uasset; do n=$(basename $f .uasset); [[ " $MEN " == *" $n "* ]] || echo $n; done)
i=0; for two in $(echo $W | xargs -n2 | tr ' ' ','); do export PEOPLE=$two; i=$((i+1)); try women$i 600 $B/UnrealEditor-Cmd $P -nullrhi $COMMON -ExecCmds="py $S"; done
du -sh $O
exit 0
