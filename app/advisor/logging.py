"""Keep successful progress polling out of operational INFO logs."""
import logging
import re

PATTERN = re.compile(r'/api/crs/[^/]+/autocab/jobs/job-[^/?]+(?:/events)?(?:\?.*)?$')


def is_progress_poll(method, path, status):
    return method == 'GET' and status == 200 and bool(PATTERN.fullmatch(path))


class ProgressAccessFilter(logging.Filter):
    def filter(self, record):
        args = record.args
        if isinstance(args, tuple) and len(args) == 5:
            return not is_progress_poll(args[1], args[2], args[4])
        return True
