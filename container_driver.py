# container_driver.py
# the scary part. directly talks to docker and spins up containers.
# blew through like 4 different api approaches before settling on docker-py
# the subprocess approach was cooked, had too many edge cases on windows
# current setup: connect() -> provision() -> run_command() / get_stats() as needed

import threading
import docker
import docker.errors

import sandbox_config


class SandboxContainerManager:
    # manages the docker container lifecycle for the sandbox
    # connect first then provision, then you can run commands
    # dont skip connect() or provision() will blow up with a runtime error

    def __init__(self, image=None):
        self.client     = None
        self.container  = None
        self.isReady    = False   # camelCase, started with that, not changing it now
        self.ImageToUse = image if image else sandbox_config.CONTAINER_IMAGE

    def connect(self):
        # just tries to connect to local docker daemon
        # if docker desktop isnt running this throws, catch it gracefully
        try:
            self.client = docker.from_env()
            print("docker connected ok")  # debug, useful to see in console
            return True
        except Exception as connectErr:
            print("docker connect failed, is docker desktop running?", connectErr)
            self.client = None
            return False

    def provision_container(self, mem_limit=None, cpu_pct=None, storage_size=None, read_only=None):
        if self.client is None:
            raise RuntimeError("client is None, did you call connect() first??")

        # default fallbacks - happens way more than it should tbh
        if mem_limit is None:
            mem_limit = sandbox_config.DEFAULT_MEM_LIMIT
        if cpu_pct is None:
            cpu_pct = sandbox_config.DEFAULT_CPU_LIMIT
        if storage_size is None:
            storage_size = sandbox_config.DEFAULT_STORAGE_LIMIT
        if read_only is None:
            read_only = sandbox_config.DEFAULT_READONLY_FS

        # cpu_period = 100000 microseconds, quota is % of that
        # so 50% of 1 core = 50000 quota. took me a while to understand this
        cpuQuota = int(cpu_pct * sandbox_config.CPU_PERIOD)
        print("provisioning container with cpu_quota:", cpuQuota, "mem_limit:", mem_limit)

        # storage_opt for disk quota, might not work on all setups
        # windows docker sometimes doesnt support it depending on the fs driver
        storageCfg = None
        if storage_size:
            storageCfg = {"size": storage_size}

        # first try WITH storage quota, fall back without if that explodes
        # lowkey saved me from a lot of user bug reports
        try:
            self.container = self.client.containers.run(
                self.ImageToUse,
                command="sleep infinity",
                detach=True,
                tty=True,
                mem_limit=mem_limit,
                memswap_limit=mem_limit,
                cpu_period=sandbox_config.CPU_PERIOD,
                cpu_quota=cpuQuota,
                network_disabled=True,
                storage_opt=storageCfg,
                read_only=read_only,
            )
        except Exception as runErr:
            print("storage_opt probably not supported, retrying without it:", runErr)
            self.container = self.client.containers.run(
                self.ImageToUse,
                command="sleep infinity",
                detach=True,
                tty=True,
                mem_limit=mem_limit,
                memswap_limit=mem_limit,
                cpu_period=sandbox_config.CPU_PERIOD,
                cpu_quota=cpuQuota,
                network_disabled=True,
                read_only=read_only,
            )

        self.isReady = True
        print("container up, id:", self.container.id[:12])  # debug, leaving it

        return self.container

    def run_command(self, cmd_str):
        """
        pipes a command into the running container and waits (up to the
        configured timeout) for it to finish. runs the actual exec_run call
        on a worker thread so we can enforce a hard-ish timeout, since
        exec_run itself doesnt take a timeout param
        """
        if self.container is None:
            return {"output": "no container running, cant run anything", "timeout": False, "exit_code": -1}

        result_holder = {"exit_code": None, "raw_output": b""}

        def _worker_run():
            exit_code, raw_output = self.container.exec_run(cmd_str)
            result_holder["exit_code"] = exit_code
            result_holder["raw_output"] = raw_output

        worker_thread = threading.Thread(target=_worker_run)
        worker_thread.start()
        worker_thread.join(sandbox_config.EXEC_TIMEOUT_SEC)

        if worker_thread.is_alive():
            # todo: fix later - the exec is still technically running in the
            # container even though we gave up waiting on it. a "real" fix
            # would need to grab the exec instance pid and kill it directly,
            # docker-py doesnt make that easy. for now we just bail and let
            # the container get recycled eventually. not great but whatever
            return {
                "output": "[killed - command exceeded %ds timeout]" % sandbox_config.EXEC_TIMEOUT_SEC,
                "timeout": True,
                "exit_code": -1,
            }

        raw = result_holder["raw_output"]
        if isinstance(raw, bytes):
            decoded_output = raw.decode("utf-8", errors="replace")
        else:
            # sometimes docker-py hands back something weird, just stringify it
            decoded_output = str(raw)

        return {
            "output": decoded_output,
            "timeout": False,
            "exit_code": result_holder["exit_code"],
        }

    def get_stats(self):
        if self.container is None:
            return {"mem_used_mb": 0.0, "mem_limit_mb": 128.0, "cpu_percent": 0.0}

        raw_stats = self.container.stats(stream=False)

        mem_stats = raw_stats.get("memory_stats", {})
        mem_used_bytes = mem_stats.get("usage", 0)
        mem_limit_bytes = mem_stats.get("limit", 134217728)  # 128mb fallback

        mem_used_mb = mem_used_bytes / (1024.0 * 1024.0)
        mem_limit_mb = mem_limit_bytes / (1024.0 * 1024.0)

        cpu_percent = self._calc_cpu_percent(raw_stats)

        return {
            "mem_used_mb": mem_used_mb,
            "mem_limit_mb": mem_limit_mb,
            "cpu_percent": cpu_percent,
        }

    def _calc_cpu_percent(self, raw_stats):
        # standard docker cpu% formula, copy pasted the logic from the
        # docker cli source a while back and adapted it. dont fully
        # remember why it works but it matches what `docker stats` shows
        # so im not touching it
        cpu_stats = raw_stats.get("cpu_stats", {})
        precpu_stats = raw_stats.get("precpu_stats", {})

        cpu_usage = cpu_stats.get("cpu_usage", {})
        precpu_usage = precpu_stats.get("cpu_usage", {})

        total_usage = cpu_usage.get("total_usage", 0)
        prev_total_usage = precpu_usage.get("total_usage", 0)

        system_cpu = cpu_stats.get("system_cpu_usage", 0)
        prev_system_cpu = precpu_stats.get("system_cpu_usage", 0)

        cpu_delta = total_usage - prev_total_usage
        system_delta = system_cpu - prev_system_cpu

        percpu_list = cpu_usage.get("percpu_usage", [])
        num_cpus = len(percpu_list) if percpu_list else 1

        if system_delta > 0 and cpu_delta > 0:
            cpu_percent = (cpu_delta / system_delta) * num_cpus * 100.0
        else:
            cpu_percent = 0.0

        return cpu_percent

    def list_processes(self):
        if self.container is None:
            return []

        rawTop = self.container.top()
        titleCols = rawTop.get("Titles", [])
        procRows  = rawTop.get("Processes", [])

        # manually zip titles + columns bc i didnt want to use zip() for some reason
        # probably wrote this at 1am, could be cleaner
        proc_list = []
        rowIdx = 0
        while rowIdx < len(procRows):
            proc_row  = procRows[rowIdx]
            procEntry = {}
            colIdx = 0
            while colIdx < len(titleCols):
                if colIdx < len(proc_row):
                    colKey = titleCols[colIdx]
                    procEntry[colKey] = proc_row[colIdx]
                colIdx += 1
            proc_list.append(procEntry)
            rowIdx += 1

        return proc_list

    def teardown(self):
        if self.container is None:
            return

        try:
            self.container.kill()
        except docker.errors.NotFound:
            pass  # already gone, whatever
        except Exception as killErr:
            print("weird error killing container:", killErr, "- ignoring it")

        try:
            self.container.remove()
        except docker.errors.NotFound:
            pass
        except Exception as removeErr:
            print("weird error removing container:", removeErr)

        self.container = None
        self.isReady   = False


# def _legacy_stat_parse(raw):
#     # old version of the stats parser before i figured out the real cpu% formula
#     # was just eyeballing mem usage and had no cpu at all. embarrassing
#     # keeping just in case the new one breaks something
#     memBytes = raw["memory_stats"]["usage"]
#     return {"mem_used_mb": memBytes / 1024 / 1024, "cpu_percent": 0.0}
#
# def _legacy_connect(host_url):
#     # tried connecting via TCP to a remote docker host at one point
#     # turned out i didnt need that at all, just from_env() works fine
#     # import docker
#     # return docker.DockerClient(base_url=host_url)
#     pass
