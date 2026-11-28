/*
    Events functions.
*/

const eventSource = new EventSource('/events');

const statusConfig = {
    "wifi_rssi": {
        title: "WIFI",
        format: v => v + " dBm"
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
    card_uid: {
        title: "CARD",
        format: v => v !== null ? "🟢" : "⚪"
    },
    distance: {
        title: "RADAR",
        format: v => (v / 100) + " m"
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

        if (key === "card_uid") {
            handler_card(data[key]);
        }
    }
});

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
                message = 'Введен неверный старый пароль.';
                break;
            case 'invalid-new':
                message = 'Повтор нового пароля введён неверно.';
                break;
            case 'ok':
                message = 'Пароль успешно изменен.';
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
        div.innerHTML = key + ': ' + info[key];
        out.appendChild(div);
    }
}

// data: {sensor_value}
function initSensorData() {
    let sensor = document.getElementById('sensor');
    sensor.value = sensor_value;
    let sensor_output = document.getElementById('valueOutput');
    sensor_output.value = sensor_value / 10;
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


if (document.getElementById('security')) {
    window.addEventListener('load', initSecurityData);
}

if (document.getElementById('security_update')) {
    window.addEventListener('load', initSecurityUpdateData);
}

if (document.getElementById('index_info')) {
    window.addEventListener('load', initIndexData);
}

if (document.getElementById('sensor')) {
    window.addEventListener('load', initSensorData);
}

if (document.getElementById('settings')) {
    window.addEventListener('load', initSettingsData);
}