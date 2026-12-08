from django.apps import AppConfig


class EmailAuthConfig(AppConfig):
    """
    App de Atalaya encargada de todo lo relacionado a verificación de
    cuentas por correo (Gmail): registro con código OTP, reenvío de
    código, MFA (segundo factor tipo Authenticator), recuperación de
    contraseña y envío de notificaciones/adjuntos por correo mediante
    una cola interna.

    Se encarga exclusivamente de correo + identidad; WhatsApp y las
    alertas viven en el paquete atalaya.
    """

    default_auto_field = "django.db.models.BigAutoField"
    name = "email_auth"
    verbose_name = "Verificación de Correo (MFA / Recuperación)"
