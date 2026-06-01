from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, IntegerField, TextAreaField, FileField, SelectField
from wtforms.validators import DataRequired, Length, Optional, Regexp, NumberRange

class LoginForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired()])
    pin = PasswordField('4-digit PIN', validators=[DataRequired(), Regexp(r'^\d{4}$')])

class RegisterForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired(), Length(min=3)])
    pin = PasswordField('4-digit PIN', validators=[DataRequired(), Regexp(r'^\d{4}$')])
    role = SelectField('Role', choices=[('employee','Employee'),('admin','Admin')])

class ItemForm(FlaskForm):
    name = StringField('Name', validators=[DataRequired()])
    barcode = StringField('Barcode', validators=[Optional()])
    quantity = IntegerField('Quantity', validators=[DataRequired(), NumberRange(min=0)])
    description = TextAreaField('Description', validators=[Optional()])
    image = FileField('Image', validators=[Optional()])

class CheckoutForm(FlaskForm):
    barcode = StringField('Barcode', validators=[Optional()])
    item_id = StringField('Item ID', validators=[Optional()])
    qty = IntegerField('Quantity', validators=[DataRequired(), NumberRange(min=1)])
    job_id = StringField('Job ID', validators=[Optional()])
    note = TextAreaField('Note', validators=[Optional()])

class RequestForm(FlaskForm):
    item_name = StringField('Item Name', validators=[DataRequired()])
    qty = IntegerField('Quantity', validators=[DataRequired(), NumberRange(min=1)])
    note = TextAreaField('Note', validators=[Optional()])

class ServiceChecklistForm(FlaskForm):
    service_name = StringField('Service Name', validators=[DataRequired()])
    required_photo_types = TextAreaField('Required Photo Types', validators=[Optional()])

class JobForm(FlaskForm):
    job_name = StringField('Job Name', validators=[DataRequired()])
    service_id = StringField('Service ID', validators=[Optional()])
    address = StringField('Address', validators=[Optional()])
    assigned_to = StringField('Assign To', validators=[Optional()])
    scheduled_at = StringField('Scheduled At', validators=[Optional()])
    notes = TextAreaField('Notes', validators=[Optional()])

class PhotoUploadForm(FlaskForm):
    photo = FileField('Photo', validators=[DataRequired()])
