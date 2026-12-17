# WebService

`WebService` is a Uvoxio service that starts an HTTP server, attaches application routes, and provides routes with access to shared settings, runtime parameters, and device status information.

## Wi-Fi Dependency

The service declares the following dependency:

```text
DEPENDS = ("WiFiService",)
```

Therefore, Supervisor will not start `WebService` until the registered `WiFiService` reports `ready == True`.

## HTTP Server Configuration

Server settings are read from the service's `web_server` configuration section:

| Parameter | Default   | Purpose                              |
|-----------|-----------|--------------------------------------|
| `host`    | `0.0.0.0` | Server bind address                  |
| `port`    | `80`      | HTTP server TCP port                 |
| `auth`    | `None`    | Optional authorization factory/class |

If `auth` is specified, WebService creates an authorization object using the `WEB_SERVER_USERNAME` and `WEB_SERVER_PASSWORD` settings:

```text
auth(
    self.settings.get("WEB_SERVER_USERNAME"),
    self.settings.get("WEB_SERVER_PASSWORD")
)
```

The resulting object is passed to `web.App` as the `auth` parameter. If `auth` is not specified, the server is created without this authorization object.

## Server and Route Initialization

During initialization, WebService:

1. starts `client.serve()` in a separate asyncio task if the server is not already running;
2. creates a route set using the `routes` factory passed to the constructor;
3. calls `await routes.setup()` to register and configure routes.

The route factory receives the following arguments:

```text
routes(
    client,
    self.settings,
    self.bus,
    self.health_handler,
    self.get_params_handler,
    path_html=self._path_html,
    debug=self.debug
)
```

Thus, HTTP routing and request handlers are implemented outside `WebService` and are defined by the application through `routes`.

## Static Asset Directory

WebService resolves the HTML asset directory using `resolve_html_path()`. It checks two paths in the following order:

1. `path_html` from configuration; if not specified, `/rom` is used.
2. `path_html_fallback` from configuration; if not specified, `/lib/example_app/web/html` is used.

For each directory, the service calls `os.listdir(path)`. The first accessible directory is selected and passed to the route factory as `path_html`.

Example configuration:

```text
{
    "web_server": {
        "host": "0.0.0.0",
        "port": 80,
        "auth": BasicAuth
    },
    "path_html": "/rom",
    "path_html_fallback": "/lib/example_app/web/html"
}
```

If neither directory is accessible, `resolve_html_path()` raises `OSError("HTML directory not found")`.

Typical values for the two launch modes:

| Launch environment            | Primary path        | Fallback path               |
|-------------------------------|---------------------|-----------------------------|
| Uvoxio firmware with ROMFS    | `/rom`              | `/lib/example_app/web/html` |
| Standard MicroPython firmware | `/rom` (if present) | `/lib/example_app/web/html` |

The path is selected based on actual directory availability, not solely on its name or build mode. The values can therefore be overridden through configuration when necessary.

## State and Parameter Handlers

WebService passes two handlers to the route factory.

### `health_handler()`

Returns the result of `Health.report()`, passing the current `WiFi rssi` parameter:

```text
self.health.report(
    rssi=self.params.get("WiFi rssi")
)
```

This gives HTTP routes a unified way to obtain a prepared device-status object. The fields included in the report are determined by the `Health` implementation.

### `get_params_handler(name=None, default=None)`

Provides access to the shared `ParameterBuffer`:

- if `name` is provided, returns `params.get(name, default)`;
- if no name is provided, returns `params.all()` — all available parameters.

Routes can use this method without accessing the service's internal parameter object directly.

## Periodic Step

The class defines `SLEEP = 10`. The `step()` method in the provided implementation is empty (`pass`); no separate periodic work is currently performed.

## Responsibility Boundaries

`WebService` is responsible for starting the HTTP server, passing dependencies and helper handlers to the route factory, and selecting the static asset directory.

The class itself does not define specific URLs, HTTP methods, JSON response formats, HTML pages, or endpoint business logic. These details are implemented by the `routes` factory.
