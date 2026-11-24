from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import SetPasswordForm, UserCreationForm
from django.core.validators import RegexValidator

from sgr_project.forms import SgrForm, SgrFormMixin

User = get_user_model()


class RegistrationForm(SgrFormMixin, UserCreationForm):
    email = forms.EmailField(label='Correo electrónico', widget=forms.EmailInput(attrs={'class': 'form-control'}))

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'email')
        labels = {'username': 'Usuario'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-control')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('No fue posible registrar esa dirección de correo.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.is_active = False
        if commit:
            user.save()
        return user


class EmailForm(SgrForm):
    email = forms.EmailField(
        label='Correo electrónico',
        widget=forms.EmailInput(attrs={'class': 'form-control', 'autocomplete': 'email'}),
    )


class OTPForm(SgrForm):
    code = forms.CharField(
        label='Código de verificación',
        min_length=6,
        max_length=6,
        validators=[RegexValidator(r'^\d{6}$', 'Ingresa los 6 dígitos del código.')],
        widget=forms.TextInput(attrs={
            'autocomplete': 'one-time-code',
            'inputmode': 'numeric',
            'class': 'form-control',
        }),
    )


class SecureSetPasswordForm(SgrFormMixin, SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-control')


class ChangePasswordStartForm(SgrForm):
    current_password = forms.CharField(
        label='Contraseña actual',
        widget=forms.PasswordInput(attrs={'autocomplete': 'current-password', 'class': 'form-control'}),
    )


class ChangePasswordFinishForm(SecureSetPasswordForm):
    code = forms.CharField(
        label='Código de verificación',
        min_length=6,
        max_length=6,
        validators=[RegexValidator(r'^\d{6}$', 'Ingresa los 6 dígitos del código.')],
        widget=forms.PasswordInput(attrs={
            'autocomplete': 'one-time-code',
            'inputmode': 'numeric',
            'class': 'form-control',
        }),
    )