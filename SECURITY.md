# Security Policy

## Supported Versions

| Version | Supported |
| ------- | --------- |
| 0.2.x   | Yes       |
| < 0.2.0 | No        |

## Built-in Safety Controls

Because Echo MCP exposes GUI automation, process control, and filesystem tools to an LLM client, high-risk operations are guarded by environment variables:

- **`ECHO_MCP_ALLOW_UNSAFE`** (default: unset / `0`): Required (`ECHO_MCP_ALLOW_UNSAFE=1`) to enable `system_power`, `kill_process`, `delete_file`, `launch_application`, `get_environment_variable`, and private/loopback IP downloads in `download_file`.
- **`ECHO_MCP_WORKSPACE`** (optional): When set to a directory path, restricts `list_directory`, `read_file_content`, `write_to_file`, `delete_file`, `create_directory`, `download_file`, and `web_scrape_to_file` to paths inside that directory.

## Reporting a Vulnerability

Please report security vulnerabilities privately via email to **hmahibala@gmail.com** with steps to reproduce and affected version details. Avoid opening public GitHub issues for unpatched security vulnerabilities.
