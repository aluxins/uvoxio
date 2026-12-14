/*
    Events functions.
*/

const eventSource = new EventSource('/events');

const statusConfig = {
    "wifi_rssi": {
        title: "RSSI",
        format: v => parseInt(v) + " dBm"
    },
    ram_percent: {
        title: "RAM",
        format: v => v + " %"
    },
    uptime: {
        title: "UP",
        format: v => {
            const d = v / 86400 | 0;
            const h = v / 3600 % 24 | 0;
            const m = v / 60 % 60 | 0;
            const s = v % 60;
            return `${d ? d + 'd ' : ''}${h ? h + 'h ' + m + 'm' : m ? m + 'm ' + s + 's' : s + 's'}`;
        }
    },
    "WiFi connection": {
        title: "WIFI",
        format: v => v !== false ? "🟢" : "⚪"
    },
    "MQTT connection": {
        title: "MQTT",
        format: v => v !== false ? "🟢" : "⚪"
    }
};

eventSource.onerror = function () {
    if (this.readyState === EventSource.CONNECTING) {
        console.log(`Reconnect Event Source (readyState=${this.readyState})...`);
    } else {
        console.error("Event Source error.");
    }
};

eventSource.addEventListener("profiler", (event) => {
    const data = JSON.parse(event.data);
    console.log(data);
});

eventSource.addEventListener("status", (event) => {
    const data = JSON.parse(event.data);
    console.log(data);
    for (const key in data) {
        const div = document.getElementById(key);
        const cfg = statusConfig[key];
        if (div && cfg) {
            const value = cfg.format(data[key]);
            if (value !== div.innerHTML) {
                div.classList.add("status-bar-item");

                setTimeout(() => {
                    div.innerHTML = value;
                    div.classList.remove("status-bar-item");
                }, 180);
            }
        }

        /*if (key === "card_uid") {
            handler_card(data[key]);
        }*/
    }
});
/*
function handler_card(card) {
    const input = document.querySelector('#key');
    const item = document.getElementById(card);
    if (input) {
        input.value = card;
    }
    if (item) {
        const elements = document.querySelectorAll('.key_select');
        elements.forEach(function (element) {
            element.classList.remove('key_select');
        });

        item.classList.add('key_select')
    }
}
*/

/*
    Init Data functions.
*/

function initSecurityData() {
    if (typeof validate !== 'undefined') {
        const parentForm = document.querySelector('#security');
        const messageError = document.createElement('div');
        let message = '';
        switch (validate[0]) {
            case 'invalid-old':
                message = 'The old password entered is incorrect.';
                break;
            case 'invalid-new':
                message = 'The new password was not entered correctly in the confirmation field.';
                break;
            case 'ok':
                message = 'Password successfully changed.';
                break;
            default:
                message = '';
                break;
        }
        if (message) {
            messageError.innerText = message;
            if (validate[0] !== 'ok') {
                messageError.classList.add('error');
            } else {
                messageError.classList.add('success');
            }
            parentForm.insertBefore(messageError, parentForm.firstChild)
        }
    }
}


// validate = [validate]
function initSecurityUpdateData() {
    url = '/security?validate=' + validate[0];
    setTimeout(() => {
        window.location.replace(url);
    }, 1000);
}


// info = {'MemoryUsage': '100kB/200kB (50%)', 'Platform': 'esp32', 'ChipFrequency': '160MHz'}
function initIndexData() {
    const out = document.querySelector('#index_info');
    for (const key in info) {
        const div = document.createElement('div');
        div.className = 'info-item';
        div.innerHTML = '<span class="info-label">' + key + '</span>\n<span class="info-value">' + info[key] + '</span>';
        out.appendChild(div);
    }
}

function initSettingsData() {
    const inputs = document.querySelectorAll('input.settings');

    inputs.forEach(input => {
        const key = input.id;
        if (key in values) {
            input.value = values[key];
        }
    });
}

function renderZigbeeDevices() {
    const container = document.getElementById('zigbee_devices');
    container.innerHTML = '';

    if (typeof zigbee_devices !== 'undefined' && zigbee_devices !== null) {
        for (const [id, device] of Object.entries(zigbee_devices)) {
            const card = document.createElement('div');
            card.className = 'zigbee-device';

            const features = [...(device.features || [])].join(', ');
            const attributes = Object.keys(device.state || {}).length;

            const state = Object.entries(device.state || {})
                .map(([key, value]) => `${key}: ${value}`)
                .join(' | ');

            card.innerHTML = `
            <div class="zigbee-device-header">
                <strong>Device #${id}</strong>
                <span>Short address: ${device.short_addr}</span>
            </div>

            <div class="zigbee-device-info">
                <div>
                    <span>Features</span>
                    <span>${features || '—'}</span>
                </div>
                <div>
                    <span>Attributes</span>
                    <span>${attributes}</span>
                </div>
                <div class="zigbee-device-state">
                    <span>State</span>
                    <span>${state || '—'}</span>
                </div>
            </div>
            `;

            container.appendChild(card);
        }
    }
}

function renderZigbeeLogs() {
    const container = document.getElementById('zigbee_logs');

    container.innerHTML = `
        <div class="zigbee-log-header">
            <span>ID</span>
            <span>SIGNAL</span>
            <span>STATUS</span>
        </div>
    `;

    if (typeof zigbee_logs !== 'undefined' && zigbee_logs !== null) {
        for (const log of zigbee_logs) {
            const row = document.createElement('div');
            row.className = 'zigbee-log-item';

            const statusClass = log.status === 0
                ? 'status-ok'
                : 'status-error';

            row.innerHTML = `
            <span class="log-id">${log.id}</span>
            <span class="log-signal">${log["SIGNAL:"]}</span>
            <span class="log-status ${statusClass}">
                ${log.status}
            </span>
        `;

            container.appendChild(row);
        }
    }
}

if (document.getElementById('zigbee_devices')) {
    window.addEventListener('load', renderZigbeeDevices);
}

if (document.getElementById('zigbee_logs')) {
    window.addEventListener('load', renderZigbeeLogs);
}

if (document.getElementById('security')) {
    window.addEventListener('load', initSecurityData);
}

if (document.getElementById('security_update')) {
    window.addEventListener('load', initSecurityUpdateData);
}

if (document.getElementById('index_info')) {
    window.addEventListener('load', initIndexData);
}

if (document.getElementById('settings')) {
    window.addEventListener('load', initSettingsData);
}