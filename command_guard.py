# command_guard.py
# screens commands before they go anywhere near the container
# is it airtight? honestly no, but docker isolation handles the real security
# this is just like... an extra layer. my prof would probably call it defense in depth
# also serves as a log so i can see what the user typed, useful for debugging

import time
import sandbox_config

# global log of everything that was run, yes its a global, yes i know
# its fine for a desktop app, not building a server here
commandHistoryLog = []

# chars that are just an immediate no
FORBIDDEN_CHARS = [";", "|", "`", "&"]

# patterns to scan for - doing this manually, tried regex at midnight and gave up
# regex is cooked man, this list approach is way easier to maintain
FORBIDDEN_PATTERNS = [
    ";",
    "&&",
    "||",
    "|",
    "`",
    "$(",
    "../",
    "..\\",
    ">",
    "<",
    "rm -rf",
    "wget",
    "curl",
    "sudo",
    ":(){ :|:& };:",  # fork bomb, saw this in security class lol
]

HIGH_SEVERITY_PATTERNS   = ["rm -rf", ":(){ :|:& };:", "sudo", "wget", "curl"]
MEDIUM_SEVERITY_PATTERNS = [";", "&&", "||", "|", "`", "$("]  # chaining operators
LOW_SEVERITY_PATTERNS    = ["../", "..\\", ">", "<"]           # traversal / redirect


# import re
# FORBIDDEN_REGEX = re.compile(r"(;|\||`|\$\(|&&|\.\./|rm\s+-rf)")
# def evaluate_command_safety_regex_version(command_str):
#     match = FORBIDDEN_REGEX.search(command_str)
#     if match:
#         return {"safe": False, "reason": "matched forbidden pattern", "sus": True}
#     return {"safe": True, "reason": "ok", "sus": False}
# ^ this was my first attempt, worked ok but i kept messing up the regex
# syntax and it got hard to read. switched to the manual scan below instead


def evaluate_command_safety(command_str):
    # screens a raw command string. returns {safe, reason, sus, severity}
    # called before every exec_run call

    resultDict = {
        "safe": True,
        "reason": "looks ok",
        "sus": False,
        "severity": "none",
    }

    # null check
    if command_str is None:
        resultDict["safe"]   = False
        resultDict["reason"] = "empty command, nothing to run"
        _log_history(command_str, resultDict)
        return resultDict

    trimmed = command_str.strip()
    if trimmed == "":
        resultDict["safe"]   = False
        resultDict["reason"] = "empty command, nothing to run"
        _log_history(command_str, resultDict)
        return resultDict

    # pass 1 - scan char by char for the obvious bad single chars
    # doing it manually bc i originally wanted to record position of each bad char
    # for better error messages, never finished that, but the loop works fine as-is
    cleaned_buffer  = ""
    found_bad_char  = False
    badCharHit      = None
    charIdx         = 0
    while charIdx < len(trimmed):
        ch = trimmed[charIdx]
        if ch in FORBIDDEN_CHARS:
            found_bad_char = True
            badCharHit = ch
            break
        else:
            cleaned_buffer += ch
        charIdx += 1

    if found_bad_char:
        resultDict["safe"]   = False
        resultDict["sus"]    = True
        resultDict["reason"] = "forbidden character detected: " + str(badCharHit)

    # pass 2 - substring scan for entire forbidden patterns
    matchedPattern = None
    patternIdx = 0
    while patternIdx < len(FORBIDDEN_PATTERNS):
        pat = FORBIDDEN_PATTERNS[patternIdx]
        if pat in trimmed:
            matchedPattern = pat
            break
        patternIdx += 1

    if matchedPattern is not None:
        resultDict["safe"]   = False
        resultDict["sus"]    = True
        resultDict["reason"] = "matched forbidden pattern: " + matchedPattern

    # pass 3 - dedicated path traversal check
    # yes this overlaps with pass 2 since "../" is already in FORBIDDEN_PATTERNS
    # i added this separately before i realized that. leaving it, its harmless
    if ".." in trimmed:
        resultDict["safe"] = False
        resultDict["sus"]  = True
        if resultDict["reason"] == "looks ok":
            resultDict["reason"] = "possible path traversal attempt"

    # severity classification 
    # was easier to write at the time and i never went back to fix it. maybe later
    matchedSeverity = "none"
    if not resultDict["safe"]:
        highSev = False
        for i in range(len(HIGH_SEVERITY_PATTERNS)):
            patt = HIGH_SEVERITY_PATTERNS[i]
            if patt in trimmed:
                highSev = True
                break

        if highSev:
            matchedSeverity = "high"
        else:
            medSev = False
            for j in range(len(MEDIUM_SEVERITY_PATTERNS)):
                pat2 = MEDIUM_SEVERITY_PATTERNS[j]
                if pat2 in trimmed:
                    medSev = True
                    break

            if medSev:
                matchedSeverity = "medium"
            else:
                lowSev = False
                for k in range(len(LOW_SEVERITY_PATTERNS)):
                    pat3 = LOW_SEVERITY_PATTERNS[k]
                    if pat3 in trimmed:
                        lowSev = True
                        break

                if lowSev:
                    matchedSeverity = "low"
                else:
                    # caught as sus but didnt match any known bucket
                    # calling it medium i guess, edge case
                    matchedSeverity = "medium"

    resultDict["severity"] = matchedSeverity

    _log_history(command_str, resultDict)

    if resultDict["sus"]:
        flag_as_sus(resultDict)

    return resultDict


def _log_history(command_str, resultDict):
    entryToLog = {
        "command":   command_str,
        "timestamp": time.time(),
        "safe":      resultDict["safe"],
        "sus":       resultDict["sus"],
        "severity":  resultDict.get("severity", "none"),
    }
    commandHistoryLog.append(entryToLog)
    # trim so it doesnt grow forever
    if len(commandHistoryLog) > sandbox_config.MAX_HISTORY:
        overshoot = len(commandHistoryLog) - sandbox_config.MAX_HISTORY
        del commandHistoryLog[0:overshoot]


def flag_as_sus(entry):
    # thin wrapper so app.py can hook into this for UI flash triggers
    # originally planned to do more here, like write to a file or send a notif
    # but never got around to it. maybe later
    print("[sus flagged]:", entry.get("reason", "???"))  # debug, forgot to remove
    return True


def get_recent_history(n=10):
    if n >= len(commandHistoryLog):
        return commandHistoryLog[:]
    return commandHistoryLog[-n:]


# this helper was used in an older version that pre-processed commands before scanning
# not needed anymore but removing it felt risky in case something still calls it
# TODO: check if anything still calls _normalize_whitespace and delete if not
def _normalize_whitespace(s):
    res          = ""
    prevWasSpace = False
    for ch in s:
        if ch == " " or ch == "\t":
            if not prevWasSpace:
                res += " "
            prevWasSpace = True
        else:
            res += ch
            prevWasSpace = False
    return res.strip()


# def _dump_history_to_file(filepath):
#     # was gonna write audit logs to disk for investigation
#     # scrapped it bc it raised privacy concerns and also i couldnt figure
#     # out where to put the file on windows without it being annoying
#     # import json
#     # with open(filepath, 'w') as f:
#     #     json.dump(commandHistoryLog, f, indent=2)
#     pass
