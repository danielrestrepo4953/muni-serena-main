from contextvars import ContextVar

current_request = ContextVar('auditoria_current_request', default=None)