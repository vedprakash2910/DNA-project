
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
    error_code = "bad_request"

    def __init__(self, message):
        self.message = message
        super().__init__(message)


class MissingSequenceError(DNAAppError):
    status_code = 400
    error_code = "missing_sequence"


class InvalidSequenceError(DNAAppError):
    status_code = 400
    error_code = "invalid_sequence"


class ReportSequenceTooLongError(DNAAppError):
    status_code = 413
    error_code = "sequence_too_long"


class InvalidAnnotationError(DNAAppError):
    status_code = 422
    error_code = "invalid_annotation"


class ReportGenerationError(DNAAppError):
    status_code = 500
    error_code = "report_generation_failed"


class PDFNotAvailableError(DNAAppError):
    status_code = 501
    error_code = "pdf_not_available"

