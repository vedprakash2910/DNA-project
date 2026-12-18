
class AppError(Exception):
    status_code = 400
    code = "bad_request"

    def __init__(self, message: str | None = None):
        self.message = message or self.__class__.__name__
        super().__init__(self.message)


# Upload-related errors
class InvalidFilenameError(AppError):
    status_code = 400
    code = "invalid_filename"


class InvalidFileTypeError(AppError):
    status_code = 415
    code = "unsupported_file_type"


class FileTooLargeError(AppError):
    status_code = 413
    code = "file_too_large"


class EmptyFileError(AppError):
    status_code = 400
    code = "empty_file"


class FileEncodingError(AppError):
    status_code = 400
    code = "invalid_file_encoding"


class InvalidDNASequenceError(AppError):
    status_code = 422
    code = "invalid_dna_sequence"


class SequenceTooLongError(AppError):
    status_code = 422
    code = "sequence_too_long"


class EngineError(AppError):
    """The algorithm engine failed or returned something unexpected."""
    status_code = 500
    code = "engine_error"


# Classification and report errors
class DNAAppError(Exception):
    status_code = 400
    code = "bad_request"
    error_code = "bad_request"

    def __init__(self, message):
        self.message = message
        super().__init__(message)


class MissingSequenceError(DNAAppError):
    status_code = 400
    code = "missing_sequence"
    error_code = "missing_sequence"


class InvalidSequenceError(DNAAppError):
    status_code = 400
    code = "invalid_sequence"
    error_code = "invalid_sequence"


class ReportSequenceTooLongError(DNAAppError):
    status_code = 413
    code = "sequence_too_long"
    error_code = "sequence_too_long"


class InvalidAnnotationError(DNAAppError):
    status_code = 422
    code = "invalid_annotation"
    error_code = "invalid_annotation"


class ReportGenerationError(DNAAppError):
    status_code = 500
    code = "report_generation_failed"
    error_code = "report_generation_failed"


class PDFNotAvailableError(DNAAppError):
    status_code = 501
    code = "pdf_not_available"
    error_code = "pdf_not_available"


# Authentication-related errors
class EmailAlreadyRegisteredError(AppError):
    status_code = 409
    code = "email_already_registered"


class InvalidCredentialsError(AppError):
    """Wrong email OR wrong password - deliberately the same error for both."""
    status_code = 401
    code = "invalid_credentials"


class NotAuthenticatedError(AppError):
    """No (usable) Authorization header was sent."""
    status_code = 401
    code = "not_authenticated"
    headers = {"WWW-Authenticate": "Bearer"}


class TokenExpiredError(AppError):
    """Signature was fine but the 'exp' time has passed."""
    status_code = 401
    code = "token_expired"
    headers = {
        "WWW-Authenticate": 'Bearer error="invalid_token", error_description="token expired"'
    }


class TokenInvalidError(AppError):
    """Bad signature, malformed token, wrong algorithm, missing claims, unknown user."""
    status_code = 401
    code = "invalid_token"
    headers = {"WWW-Authenticate": 'Bearer error="invalid_token"'}


class ForbiddenError(AppError):
    """Logged in, but not allowed to access this resource."""
    status_code = 403
    code = "forbidden"


# Saved-record errors
class RecordNotFoundError(AppError):
    status_code = 404
    code = "record_not_found"


class MutationNotFoundError(AppError):
    status_code = 404
    code = "mutation_not_found"


# Saved-sequence errors
class SequenceNotFoundError(AppError):
    status_code = 404
    code = "sequence_not_found"


class DuplicateSequenceError(AppError):
    """The same user already saved this exact sequence in the same role."""
    status_code = 409
    code = "duplicate_sequence"


# Machine-learning errors
class InvalidTrainingDataError(DNAAppError):
    status_code = 422
    code = "invalid_training_data"
    error_code = "invalid_training_data"


class MLNotAvailableError(DNAAppError):
    status_code = 501
    code = "ml_not_available"
    error_code = "ml_not_available"


# --------------------------------------------------------------------------
# NCBI-related errors
# --------------------------------------------------------------------------

class InvalidAccessionError(AppError):
    status_code = 422
    code = "invalid_accession"


class AccessionNotFoundError(AppError):
    status_code = 404
    code = "accession_not_found"


class NCBIUnavailableError(AppError):
    status_code = 503
    code = "ncbi_unavailable"


class NCBIResponseError(AppError):
    status_code = 502
    code = "ncbi_response_error"
