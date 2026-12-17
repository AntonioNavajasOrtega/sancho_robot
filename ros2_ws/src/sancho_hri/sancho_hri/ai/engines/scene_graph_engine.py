import json
from threading import Event

from sancho_interfaces.srv import GetString

from .service_engine import ServiceEngine


class SceneGraphEngine(ServiceEngine):
    """Client of the building's scene graph (scene_graph/ask_text): questions and corrections about the map.

    The service is optional: without it, ask() returns None and Sancho says it has no map.
    """
    TIMEOUT_S = 40.0  # the scene graph dialog may look up several things before answering

    def __init__(self, node):
        super().__init__(node)
        self.ask_cli = self.create_client(GetString, "scene_graph/ask_text", wait=False)

    def ask(self, question, speaker=""):
        """Answer from the scene graph; speaker: the name of who asks ("" = unknown), for "mi mesa"."""
        if not self.ask_cli.service_is_ready():
            self.node.get_logger().warn("scene_graph/ask_text not available")
            return None

        req = GetString.Request()
        req.args = json.dumps({"question": question, "speaker": speaker})
        done = Event()
        future = self.ask_cli.call_async(req)
        future.add_done_callback(lambda _: done.set())
        if not done.wait(self.TIMEOUT_S):
            self.ask_cli.remove_pending_request(future)
            self.node.get_logger().warn("scene_graph/ask_text did not answer in time")
            return None

        result = future.result()
        return result.text if result and result.text else None
