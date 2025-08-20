#!/bin/bash
mkdir /home/sdt/Workspace/app/logs
mkdir /home/sdt/Workspace/app/laser
mkdir -p /home/sdt/Workspace/app/image_acquisition/capture

sudo apt install -y ethtool net-tools wakeonlan openssh-server build-essential curl vim libqt5core5a libqt5gui5 libqt5widgets5 libqt5quick5 qml-module-qtquick-window2 qml-module-qtquick2 qml-module-qtquick-dialogs qml-module-qtquick-controls qml-module-qtquick-layouts libusb-1.0-0 libqt5multimedia5 cmake gtk2-engines-pixbuf qtbase5-dev qtdeclarative5-dev

sudo apt update
sudo apt install apt-transport-https ca-certificates curl gnupg-agent software-properties-common
# 레포지토리의 GPG 키 가져오기
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo apt-key add -
# Docker APT 레포지토리를 시스템에 추가
sudo add-apt-repository "deb [arch=amd64] https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable"
# 최신버전 도커 설치
sudo apt update
sudo apt install docker-ce docker-ce-cli containerd.io
# 설치된 버전 확인
echo "현재 설치된 Docker 버전:"
sudo docker --version
# RabbitMQ setting
sudo docker run -d --restart always --name gseps-rabbitmq -p 5672:5672 -p 15672:15672 -e RABBITMQ_DEFAULT_USER=sdt -e RABBITMQ_DEFAULT_PASS=251327 -v /mnt/host/rabbitmq/data:/var/lib/rabbitmq/ rabbitmq:management