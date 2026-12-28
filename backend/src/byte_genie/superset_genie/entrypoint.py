"""Register permission-protected endpoints under the extension's namespace."""
from flask import request
from flask_appbuilder.api import expose, protect
from superset_core.rest_api.api import RestApi
from superset_core.rest_api.decorators import api

from .local import read_plan
from .modeling import build, model_summary, read_build, sources
from .service import respond, submit
from .visuals import create_visuals


@api(id="bi", name="ByteGenie business intelligence")
class ByteGenieApi(RestApi):
    class_permission_name = "ByteGenie"
    method_permission_name = {
        "models": "read",
        "model_detail": "read",
        "sources": "read",
        "build_model": "write",
        "built": "read",
        "plan": "read",
        "planned": "read",
        "visuals": "write",
    }
    csrf_exempt = False

    @expose("/models", methods=("GET",))
    @protect()
    def models(self):
        return respond(lambda client: client.list_semantic_models())

    @expose("/models/<model_id>", methods=("GET",))
    @protect()
    def model_detail(self, model_id):
        return respond(model_summary, model_id)

    @expose("/sources", methods=("GET",))
    @protect()
    def sources(self):
        return respond(sources)

    @expose("/build", methods=("POST",))
    @protect()
    def build_model(self):
        return respond(build, request.get_json(silent=True))

    @expose("/builds/<task_id>", methods=("GET",))
    @protect()
    def built(self, task_id):
        return respond(read_build, task_id)

    @expose("/plan", methods=("POST",))
    @protect()
    def plan(self):
        return respond(submit, request.get_json(silent=True))

    @expose("/plans/<task_id>", methods=("GET",))
    @protect()
    def planned(self, task_id):
        return respond(read_plan, task_id)

    @expose("/visuals", methods=("POST",))
    @protect()
    def visuals(self):
        return respond(create_visuals, request.get_json(silent=True))
