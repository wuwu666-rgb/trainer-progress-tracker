from flask import render_template
from werkzeug.exceptions import HTTPException
from werkzeug.routing import IntegerConverter, ValidationError

MAX_DATABASE_ID = 2**63 - 1

# status code: (heading, message)
MESSAGES = {
    400: ("Request not accepted", "Go back, reload the page and try again."),
    403: ("Access denied", "Your account cannot open this page."),
    404: ("Page not found", "This page does not exist, or you no longer have access to it."),
    405: ("Action not available", "This page cannot be used that way."),
    409: ("Something changed", "Go back, reload the page and try again."),
    413: ("Too much data", "Shorten your entries and try again."),
    500: ("Something went wrong", "The problem is on our side. Try again in a moment."),
}


class DatabaseIdConverter(IntegerConverter):
    """URL integers that SQLite can store. Larger values do not match any page."""

    def to_python(self, value):
        try:
            number = super().to_python(value)
        except ValueError:  # Python refuses to parse extremely long digit strings.
            raise ValidationError() from None
        if number > MAX_DATABASE_ID:
            raise ValidationError()
        return number


def error_page(error):
    title, message = MESSAGES.get(error.code, (error.name, error.description))
    # Prefer the explanation a route supplied over the general one.
    if error.description != type(error).description:
        message = error.description
    # Keep headers such as Allow, but let Flask describe the new HTML body.
    headers = [(name, value) for name, value in error.get_headers() if name.lower() != "content-type"]
    return render_template("error.html", title=title, message=message), error.code, headers


def init_errors(app):
    # Must run before routes are registered, so they pick up the converter.
    app.url_map.converters["int"] = DatabaseIdConverter
    app.register_error_handler(HTTPException, error_page)
