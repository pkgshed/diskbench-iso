# Shows the SSH login of the live system, with the root password of this
# boot, when root logs in on the screen or on the serial console. Anybody
# there could boot the computer anyway. Logins over SSH see /etc/motd
# only.
case "$(tty)" in
/dev/tty[0-9]* | /dev/ttyS[0-9]*)
	live-info
	;;
esac
