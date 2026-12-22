import os

import uvicorn

if __name__ == "__main__":
    os.umask(0o077)
    uvicorn.run(
        "finder.server:app",
        host=os.getenv("FINDER_LISTEN", "0.0.0.0"),
        port=int(os.getenv("FINDER_PORT", "8787")),
        workers=1,
        proxy_headers=False,
        access_log=False,
        server_header=False,
        timeout_keep_alive=5,
    )
