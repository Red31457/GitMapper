# test_sandbox.py
# pytest suite. mocking docker so this can run without docker desktop even
# being installed, learned about unittest.mock.patch for this and it saved
# my life honestly

import time
from unittest import mock

import pytest
import docker.errors

import sandbox_config
import command_guard
from animation_engine import StateLerpEngine, hex_to_rgb, rgb_to_hex
from container_driver import SandboxContainerManager


# 
# container_driver tests
# 

@mock.patch("container_driver.docker.from_env")
def test_provision_container_calls_run_with_limits(mock_from_env):
    mock_client = mock.MagicMock()
    mock_from_env.return_value = mock_client

    mock_container = mock.MagicMock()
    mock_container.id = "abcdef1234567890"
    mock_client.containers.run.return_value = mock_container

    mgr = SandboxContainerManager()
    mgr.connect()
    mgr.provision_container()

    call_kwargs = mock_client.containers.run.call_args.kwargs
    assert call_kwargs["mem_limit"] == "2048m"
    assert call_kwargs["cpu_period"] == 100000
    assert call_kwargs["cpu_quota"] == 50000  # now 50% default
    assert call_kwargs["network_disabled"] is True
    assert call_kwargs["storage_opt"] == {"size": "120g"}


@mock.patch("container_driver.docker.from_env")
def test_provision_container_calls_custom_limits(mock_from_env):
    mock_client = mock.MagicMock()
    mock_from_env.return_value = mock_client

    mock_container = mock.MagicMock()
    mock_container.id = "abcdef1234567890"
    mock_client.containers.run.return_value = mock_container

    mgr = SandboxContainerManager()
    mgr.connect()
    mgr.provision_container(mem_limit="256m", cpu_pct=0.75, storage_size="500m", read_only=True)

    call_kwargs = mock_client.containers.run.call_args.kwargs
    assert call_kwargs["mem_limit"] == "256m"
    assert call_kwargs["cpu_quota"] == 75000
    assert call_kwargs["storage_opt"] == {"size": "500m"}
    assert call_kwargs["read_only"] is True


@mock.patch("container_driver.docker.from_env")
def test_run_command_returns_decoded_output(mock_from_env):
    mock_client = mock.MagicMock()
    mock_from_env.return_value = mock_client

    mgr = SandboxContainerManager()
    mgr.connect()

    fake_container = mock.MagicMock()
    fake_container.exec_run.return_value = (0, b"hello output")
    mgr.container = fake_container

    result = mgr.run_command("echo hello")

    assert result["output"] == "hello output"
    assert result["timeout"] is False
    assert result["exit_code"] == 0


@mock.patch("container_driver.docker.from_env")
def test_run_command_timeout_flagged(mock_from_env, monkeypatch):
    mock_client = mock.MagicMock()
    mock_from_env.return_value = mock_client

    # shrink the timeout way down so this test doesnt take 15 real seconds
    monkeypatch.setattr(sandbox_config, "EXEC_TIMEOUT_SEC", 0.2)

    mgr = SandboxContainerManager()
    mgr.connect()

    fake_container = mock.MagicMock()

    def slow_exec_run(cmd):
        time.sleep(1.0)
        return (0, b"too slow")

    fake_container.exec_run.side_effect = slow_exec_run
    mgr.container = fake_container

    result = mgr.run_command("sleep 999")

    assert result["timeout"] is True
    assert result["exit_code"] == -1


@mock.patch("container_driver.docker.from_env")
def test_teardown_swallows_not_found_error(mock_from_env):
    mock_client = mock.MagicMock()
    mock_from_env.return_value = mock_client

    mgr = SandboxContainerManager()
    mgr.connect()

    fake_container = mock.MagicMock()
    fake_container.kill.side_effect = docker.errors.NotFound("already gone")
    fake_container.remove.side_effect = docker.errors.NotFound("already gone")
    mgr.container = fake_container

    # should NOT raise
    mgr.teardown()

    assert mgr.container is None


@mock.patch("container_driver.docker.from_env")
def test_get_stats_cpu_percent_math(mock_from_env):
    mock_client = mock.MagicMock()
    mock_from_env.return_value = mock_client

    mgr = SandboxContainerManager()
    mgr.connect()

    fake_container = mock.MagicMock()
    fake_container.stats.return_value = {
        "memory_stats": {"usage": 33554432, "limit": 134217728},  # 32mb used of 128mb
        "cpu_stats": {
            "cpu_usage": {"total_usage": 2000000000, "percpu_usage": [1000000000, 1000000000]},
            "system_cpu_usage": 20000000000,
        },
        "precpu_stats": {
            "cpu_usage": {"total_usage": 1000000000},
            "system_cpu_usage": 19000000000,
        },
    }
    mgr.container = fake_container

    stats = mgr.get_stats()

    # hand computed expected values
    expected_mem_mb = 33554432 / (1024.0 * 1024.0)
    cpu_delta = 2000000000 - 1000000000
    system_delta = 20000000000 - 19000000000
    expected_cpu_pct = (cpu_delta / system_delta) * 2 * 100.0

    assert stats["mem_used_mb"] == pytest.approx(expected_mem_mb)
    assert stats["mem_limit_mb"] == pytest.approx(128.0)
    assert stats["cpu_percent"] == pytest.approx(expected_cpu_pct)


# 
# (graphical_console tests were removed because we yeeted the python terminal)
# 


# 
# command_guard tests
# 

def test_command_guard_blocks_semicolon_injection():
    result = command_guard.evaluate_command_safety("ls ; rm -rf /")
    assert result["safe"] is False


def test_command_guard_blocks_path_traversal():
    result = command_guard.evaluate_command_safety("cat ../../etc/passwd")
    assert result["safe"] is False


def test_command_guard_allows_benign_command():
    result = command_guard.evaluate_command_safety("ls -la")
    assert result["safe"] is True


def test_command_guard_logs_history():
    command_guard.commandHistoryLog.clear()
    command_guard.evaluate_command_safety("echo one")
    command_guard.evaluate_command_safety("echo two")
    command_guard.evaluate_command_safety("echo three")

    history = command_guard.get_recent_history(10)
    assert len(history) == 3


def test_command_guard_sus_flag_severity():
    result = command_guard.evaluate_command_safety("sudo rm -rf /")
    assert result["sus"] is True
    assert result["severity"] == "high"


# 
# animation_engine tests
# 

def test_lerp_value_midpoint_precision():
    engine = StateLerpEngine(speed=0.5)
    result = engine.lerp_value(0, 100, speed=0.5, epsilon=0.0)
    assert result == pytest.approx(50.0)


def test_lerp_value_converges_over_iterations():
    engine = StateLerpEngine(speed=0.15)
    current = 0.0
    target = 200.0
    for _ in range(200):
        current = engine.lerp_value(current, target)

    assert current == pytest.approx(target, abs=0.1)


def test_lerp_color_hex_roundtrip():
    original = "#10b981"
    r, g, b = hex_to_rgb(original)
    back_to_hex = rgb_to_hex(r, g, b)
    assert back_to_hex == original

    engine = StateLerpEngine()
    same_color = engine.lerp_color(original, original)
    assert same_color == original
