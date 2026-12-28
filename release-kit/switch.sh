#!/bin/bash
# Production root operator only. Run one verb at a time.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
umask 077
[[ $EUID == 0 && -t 0 ]]
sha=${2:?Supply reviewed main SHA}
[[ $sha =~ ^[0-9a-f]{40}$ ]]
kit=/root/vortex-release
cd "$kit"
rel="/opt/vortex/releases/$sha"
web="/var/www/vortex-$sha"
current=/var/www/vortex-current
cfg=/etc/vortex/api.env
override=/etc/systemd/system/api.service.d/90-vortex.conf
hold=/etc/nginx/vortex-maintenance
mkdir -p -m 700 "$kit/state-$sha"
state="$kit/state-$sha"
trap 'echo "STOP: step failed on line $LINENO. No automatic rollback. See runbook." >&2' ERR

confirm() {
    local answer
    read -r -p "Owner gate. Type $1 $sha to proceed: " answer
    [[ $answer == "$1 $sha" ]]
}

health() {
    systemctl is-active --quiet api.service || return 1
    [[ $(curl -q --noproxy '*' --max-time 5 -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/) == 200 ]] || return 1
    [[ $(curl -q --noproxy '*' --max-time 5 -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/posts/) == 401 ]] || return 1
    [[ $(systemctl show api -p WorkingDirectory --value) == "$rel" ]] || return 1
    [[ $(ss -H -ltn 'sport = :8000' | awk '{print $4}') == 127.0.0.1:8000 ]] || return 1
    [[ $(cd / && runuser -u postgres -- psql -XqAtw -h /var/run/postgresql -p 5432 -d postgres -c "SELECT count(*) FROM pg_stat_activity WHERE application_name='vortex_messages_listener' AND usename='vortex_runtime'" 2>/dev/null) == 4 ]]
}

maintenance() {
    [[ -f $hold ]]
    local host
    [[ -s $state/hosts ]]
    while IFS= read -r host; do
        case "$host" in api.emberlylife.net|emberlylife.net|www.emberlylife.net) ;; *) return 1 ;; esac
        # Local origin only. Origin CA may be private. Require the exact hold marker.
        [[ $(curl -q --noproxy '*' -ks --resolve "$host:443:127.0.0.1" --max-time 5 -w ' %{http_code}' "https://$host/") == 'Vortex maintenance 503' ]]
    done < "$state/hosts"
}

static_switch() {
    [[ -L $current && -d $1 && -f $1/index.html ]]
    ln -s "$1" "$current.next-$sha"
    mv -Tf "$current.next-$sha" "$current"
}

case "${1:-}" in
stage)
    [[ $(systemctl is-active api) == active && $(systemctl is-active nginx) == active ]]
    [[ $(df -B1 --output=avail /opt | tail -1) -gt 2147483648 ]]
    [[ -f $cfg && $(stat -c '%u:%a' "$cfg") == 0:600 ]]
    [[ $(systemctl show api -p User --value) == edis ]]
    [[ -x /home/edis/app/venv/bin/python && -d /var/www/travelsocial ]]
    [[ ! -e $rel && ! -e $web && ! -e $override && ! -L $override ]]
    [[ ! -e $current && ! -L $current && ! -e $hold ]]
    [[ ! -e /etc/nginx/conf.d/vortex-zones.conf && ! -e /etc/nginx/snippets/vortex-proxy.conf ]]
    cd "$kit/vortex-package-$sha"
    read -r -p 'Paste the 64-character public site.tar SHA256 from your Mac: ' digest
    [[ $digest =~ ^[a-f0-9]{64}$ ]]
    printf '%s  site.tar\n' "$digest" | sha256sum -c - >/dev/null
    confirm STAGE
    # Save the old configuration privately. Do not restore it wholesale.
    cp -a /etc/nginx "$state/nginx"
    # Preserve the existing unit in place. Never dump its potentially sensitive environment.
    [[ -s /etc/nginx/nginx.conf ]]
    for dir in /opt/vortex /opt/vortex/releases; do
        [[ ! -L $dir ]]
        if [[ ! -d $dir ]]; then install -d -m 755 "$dir"; fi
        [[ $(stat -c '%u:%a' "$dir") == 0:755 ]]
    done
    install -d -m 750 -g edis "$rel"
    tar --no-same-owner -xf site.tar -C "$rel"
    chown -R root:edis "$rel"
    chmod -R u=rwX,g=rX,o= "$rel"
    install -d -o edis -g edis -m 700 "$rel/venv"
    # Use exactly the previously installed Gunicorn version. New venv only.
    gun=$(runuser -u edis -- /home/edis/app/venv/bin/python -I -B -c 'from importlib.metadata import version;print(version("gunicorn"))' 2>/dev/null)
    [[ $gun =~ ^[0-9.]+$ ]]
    cd "$rel"
    runuser -u edis -- python3.12 -I -m venv "$rel/venv" >/dev/null 2>&1
    runuser -u edis -- "$rel/venv/bin/python" -m pip --isolated install --no-cache-dir -r requirements.txt "gunicorn==$gun" >/dev/null 2>&1
    runuser -u edis -- "$rel/venv/bin/python" -m pip check >/dev/null 2>&1
    chown -R root:edis "$rel/venv"
    chmod -R u=rwX,g=rX,o= "$rel/venv"
    systemd-run --quiet --wait --pipe --collect -p User=edis -p Group=edis \
      -p "WorkingDirectory=$rel" -p "EnvironmentFile=$cfg" \
      "$rel/venv/bin/gunicorn" --check-config -k app.worker.VortexWorker app.main:app >/dev/null 2>&1
    cp -R travelsocial "$web"
    chmod -R u=rwX,go=rX "$web"
    [[ -s $web/reset-password/index.html && -s $web/js/bootstrap.js ]]
    [[ -s $web/images/auth-background.png && -s /var/www/travelsocial/index.html ]]
    grep -Fq 'js/bootstrap.js?v=08-profile' "$web/index.html"
    grep -Fq 'js/reset-password.js?v=08-profile' "$web/reset-password/index.html"
    ln -s /var/www/travelsocial "$current"
    # Split the reviewed template without replacing the actual TLS vhost.
    sed '/^server {/,$d' nginx >"$state/zones"
    sed -n '/^    access_log /,/^}$/p' nginx | sed '/^}$/d' >"$state/proxy"
    grep -q 'limit_req_zone' "$state/zones"
    grep -q 'location = /ws/messages' "$state/proxy"
    cat >>"$state/zones" <<EOF
map \$arg_v \$vortex_root {
    default $current;
    04-live /var/www/travelsocial;
    05-release /var/www/travelsocial;
    05-recovery /var/www/travelsocial;
    08-profile $web;
}
EOF
    install -m 644 "$state/zones" /etc/nginx/conf.d/vortex-zones.conf
    install -m 644 "$state/proxy" /etc/nginx/snippets/vortex-proxy.conf
    cat >"$state/unit" <<EOF
[Service]
WorkingDirectory=$rel
EnvironmentFile=
EnvironmentFile=$cfg
Environment="PATH=$rel/venv/bin:/usr/bin:/bin"
ExecStart=
ExecStart=$rel/venv/bin/gunicorn -w 4 -k app.worker.VortexWorker app.main:app --bind 127.0.0.1:8000 --forwarded-allow-ips=127.0.0.1
EOF
    touch "$state/staged"
    echo 'STAGED. Old app still active. Integrate TLS vhost snippets before cutover.'
    ;;
proxy)
    [[ -f $state/staged && -f $hold ]]
    read -r -p 'Serving TLS frontend hosts with this origin: APEX, WWW or BOTH: ' hosts
    case "$hosts" in
        APEX) echo emberlylife.net ;;
        WWW) echo www.emberlylife.net ;;
        BOTH) printf '%s\n' emberlylife.net www.emberlylife.net ;;
        *) exit 1 ;;
    esac >"$state/hosts"
    echo api.emberlylife.net >>"$state/hosts"
    grep -Fxq "$(sed -n 's|^FRONTEND_URL=https://||p' "$cfg")" "$state/hosts"
    confirm PROXY
    nginx -t >/dev/null 2>&1
    systemctl reload nginx
    sleep 2
    maintenance
    touch "$state/nginx-ok"
    echo 'Approved TLS vhosts reloaded under verified maintenance.'
    ;;
backend|retry-backend)
    [[ $(stat -c '%u:%a' "$cfg") == 0:600 ]]
    [[ -f $state/nginx-ok && -f $state/staged && -f $hold && ! -L $override ]]
    [[ $(readlink "$current") == /var/www/travelsocial ]]
    nginx -t >/dev/null 2>&1
    maintenance
    if [[ $1 == backend ]]; then
        [[ ! -e $override ]]
        confirm DEPLOY
        [[ -d /etc/systemd/system/api.service.d ]] || install -d -m 755 /etc/systemd/system/api.service.d
        install -m 644 "$state/unit" "$override"
    else
        cmp -s "$state/unit" "$override"
        confirm RETRY
    fi
    systemctl daemon-reload
    systemctl restart api.service
    for i in {1..30}; do
        if health; then
            touch "$state/backend-ok"
            echo 'Backend passed. Maintenance remains active.'
            exit 0
        fi
        sleep 1
    done
    echo 'STOP: private backend checks failed. Keep maintenance active.'
    exit 1
    ;;
frontend)
    [[ -f $state/backend-ok && -f $hold && $(readlink "$current") == /var/www/travelsocial ]]
    maintenance
    health
    echo 'Confirm old privileged credentials remediated, both pgAdmin connections tested, and origin protected.'
    confirm SECURED
    touch "$state/credentials-ok"
    confirm FRONTEND
    static_switch "$web"
    nginx -t >/dev/null 2>&1
    echo 'Static root switched. Maintenance remains active.'
    ;;
open|open-previous)
    [[ -f $state/backend-ok && -f $state/credentials-ok && -f $hold ]]
    maintenance
    health
    nginx -t >/dev/null 2>&1
    if [[ $1 == open ]]; then
        [[ $(readlink "$current") == "$web" ]]
        confirm OPEN
    else
        [[ -f $state/static-reverted && $(readlink "$current") == /var/www/travelsocial ]]
        echo 'Require the preserved frontend tested with the new restricted API and owner rollback approval.'
        confirm COMPATIBLE
    fi
    mv "$hold" "$state/hold-released"
    echo 'Traffic enabled. Start canary checks immediately.'
    ;;
hold)
    [[ -f $state/staged ]]
    touch "$hold"
    if [[ -f $state/nginx-ok ]]; then maintenance; fi
    echo 'Maintenance marker set. Check 503 responses. Existing sockets may still be open.'
    ;;
static-rollback)
    [[ -f $hold && $(readlink "$current") == "$web" ]]
    maintenance
    confirm REVERT-STATIC
    static_switch /var/www/travelsocial
    touch "$state/static-reverted"
    echo 'Previous static root selected under maintenance. Keep the upgraded API.'
    ;;
isolate)
    maintenance
    [[ -f $override ]] && cmp -s "$state/unit" "$override" || exit 1
    confirm ISOLATE
    systemctl stop api.service
    echo 'Maintenance held. Failed release stopped. Do not activate the legacy privileged service.'
    ;;
*) echo 'Use stage, hold, proxy, backend, retry-backend, frontend, open, static-rollback, open-previous or isolate and the approved SHA'; exit 2 ;;
esac
