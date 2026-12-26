#!/bin/bash
# Runs inside Epic's image. Everything detailed goes to out/, which is locked before upload; the public log only gets short lines.
UE=/home/ue4/UnrealEngine; P=$UE/Engine/Plugins/MetaHuman; O=/work/out
{ cat $UE/Engine/Build/Build.version; ls $P; ls -la $P/MetaHumanCharacter $P/MetaHumanCharacter/Content; du -sh $P/MetaHumanCharacter/Content/* ; find $P -name '*.py'; find $P -name '*.dna' -size +0; } > $O/found.txt 2>&1
[ -d $P/MetaHumanCharacter ] && echo "MetaHuman plugin: yes" || echo "MetaHuman plugin: NO"
[ -d $P/MetaHumanCharacter/Content/Optional ] && echo "Core data: yes, $(du -sh $P/MetaHumanCharacter/Content/Optional | cut -f1)" || echo "Core data: NO"
ls $UE/Engine/Binaries/Linux/ | grep -c "" | sed 's/^/engine files: /'
apt-get update -qq >/dev/null 2>&1; DEBIAN_FRONTEND=noninteractive apt-get install -y -qq mesa-vulkan-drivers libvulkan1 xvfb >/dev/null 2>&1
runuser -u ue4 -- env SIGNIN=$SIGNIN PERSON_OUT=$O timeout 14400 xvfb-run -a $UE/Engine/Binaries/Linux/UnrealEditor /work/project/Person.uproject \
  -vulkan -AllowCPUDevices -RenderOffscreen -NoSound -nosplash -unattended -stdout -FullStdOutLogOutput -ExecutePythonScript=/work/scripts/person.py > $O/unreal.log 2>&1 &
E=$!
while kill -0 $E 2>/dev/null; do sleep 20
  # The Epic sign-in page and its short code, if Unreal asks for one, are written only to the run's own log for the owner to open.
  [ -f $O/steps.txt ] && tail -n +$((${N:-0}+1)) $O/steps.txt && N=$(wc -l < $O/steps.txt)
done
wait $E; echo "Unreal finished: $?"; grep -cE "Fatal error|Unhandled Exception" $O/unreal.log | sed 's/^/crashes: /'
