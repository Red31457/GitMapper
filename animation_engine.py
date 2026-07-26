# animation_engine.py
# the lerp math brain of the whole ui. everything smooth you see on screen
# comes from this file basically. current += (target - current) * speed,
# thats it, thats the whole trick lol. did not know what "lerp" was before
# this project, now i put it in everything

import sandbox_config


class StateLerpEngine:
    """
    handles all the smooth value transitions - scrolling, colors, alpha fades,
    whatever. speed is basically how "snappy" the animation feels, 0.15 is
    a good default i landed on after messing with sliders for like an hour
    """

    def __init__(self, speed=0.15):
        self.speed = speed
        # epsilon values so stuff actually SNAPS to target instead of
        # crawling toward it forever and never quite finishing (learned this
        # the hard way, my scrollbar used to jitter infinitely lol)
        self.epsilon_px = 0.05
        self.epsilon_alpha = 0.01

    def lerp_value(self, current, target, speed=None, epsilon=None):
        if speed is None:
            speed = self.speed
        if epsilon is None:
            epsilon = self.epsilon_px

        diff = target - current
        if abs(diff) < epsilon:
            return target

        new_val = current + diff * speed
        return new_val

    def lerp_alpha(self, current, target, speed=None):
        # separate func for alpha specifically bc the epsilon is different
        # (alpha is 0..1 range not pixel range, learned this after my flash
        # animation kept "finishing" way too early looking jumpy)
        return self.lerp_value(current, target, speed=speed, epsilon=self.epsilon_alpha)

    def lerp_color(self, current_hex, target_hex, speed=None):
        cur_r, cur_g, cur_b = hex_to_rgb(current_hex)
        tgt_r, tgt_g, tgt_b = hex_to_rgb(target_hex)

        new_r = self.lerp_value(cur_r, tgt_r, speed=speed, epsilon=0.5)
        new_g = self.lerp_value(cur_g, tgt_g, speed=speed, epsilon=0.5)
        new_b = self.lerp_value(cur_b, tgt_b, speed=speed, epsilon=0.5)

        return rgb_to_hex(new_r, new_g, new_b)

    def step(self, state_dict):
        """
        takes a dict like {"scroll": (current, target), "alpha": (cur, tgt)}
        and returns a new dict with all the currents stepped one frame closer
        to their targets. not actually used everywhere (console/telemetry
        mostly just call lerp_value directly) but keeping this around bc it
        was useful for testing the engine in isolation
        """
        out = {}
        for key in state_dict:
            cur, tgt = state_dict[key]
            out[key] = self.lerp_value(cur, tgt)
        return out


#  hex/rgb helpers 
# these live at module level instead of being methods, i think i wrote them
# before i even made the class. never bothered moving them in, works fine
# where it is

def hex_to_rgb(hex_str):
    # expects "#rrggbb" format, will probably explode if you give it
    # something weird, not gonna bother validating that rn
    hex_str = hex_str.lstrip("#")
    r = int(hex_str[0:2], 16)
    g = int(hex_str[2:4], 16)
    b = int(hex_str[4:6], 16)
    return (r, g, b)


def rgb_to_hex(r, g, b):
    # clamp so we dont get garbage hex codes if a lerp overshoots slightly
    r = max(0, min(255, int(round(r))))
    g = max(0, min(255, int(round(g))))
    b = max(0, min(255, int(round(b))))
    return "#%02x%02x%02x" % (r, g, b)


# def ease_out_cubic(t):
#     # tried doing a fancier easing curve here instead of plain lerp
#     # looked kinda cool but was way overkill for this project and harder
#     # to reason about with the frame timing. plain lerp does the job.
#     # keeping this here in case i ever want to revisit it
#     return 1 - pow(1 - t, 3)
#
# def apply_easing(current, target, t, curve_fn=ease_out_cubic):
#     eased_t = curve_fn(t)
#     return current + (target - current) * eased_t


def clamp(val, lo, hi):
    # tiny helper, used in a couple places for bar widths etc
    if val < lo:
        return lo
    if val > hi:
        return hi
    return val
