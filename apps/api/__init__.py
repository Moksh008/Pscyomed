import warnings

# Our domain field "construct" shadows pydantic's deprecated BaseModel.construct alias; harmless.
warnings.filterwarnings("ignore", message='Field name "construct"', category=UserWarning)
