"""EventFlow ticket worker (Azure Functions, Python v2 model, Flex Consumption).

Queue `ticket-requests` (one message per confirmed booking) -> render an HTML e-ticket ->
private Blob container `tickets/<REFERENCE>.html`. Storage is reached with the app's managed
identity through the `TicketStorage__queueServiceUri` / `TicketStorage__blobServiceUri` settings.
A message that keeps failing goes to `ticket-requests-poison` after 5 attempts (Functions default).
"""

import json
import logging

import azure.functions as func

from ticket_render import render_ticket, validate_message

app = func.FunctionApp()
log = logging.getLogger("eventflow.tickets")


@app.function_name(name="render_ticket")
@app.queue_trigger(arg_name="msg", queue_name="%TICKET_QUEUE%", connection="TicketStorage")
@app.blob_output(arg_name="ticket", path="%TICKET_CONTAINER%/{reference}.html", connection="TicketStorage")
def render_ticket_fn(msg: func.QueueMessage, ticket: func.Out[str]) -> None:
    data = validate_message(json.loads(msg.get_body().decode("utf-8")))
    ticket.set(render_ticket(data))
    log.info("ticket rendered reference=%s dequeue_count=%s", data["reference"], msg.dequeue_count)
