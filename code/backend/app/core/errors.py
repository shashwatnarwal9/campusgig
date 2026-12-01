"""Domain errors.

Services raise these; a single handler in main.py turns them into HTTP responses.
Services never import fastapi.
"""


class DomainError(Exception):
    status_code = 400
    code = "domain_error"
    message = "Request could not be processed."

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.message)
        self.message = message or self.message


class EmailDomainNotAllowed(DomainError):
    status_code = 400
    code = "email_domain_not_allowed"
    message = "Registration is restricted to @thapar.edu institutional email addresses."


class DuplicateEmail(DomainError):
    status_code = 409
    code = "email_already_registered"
    message = "An account with this email already exists."


class DuplicateRollNo(DomainError):
    status_code = 409
    code = "roll_no_already_registered"
    message = "An account with this roll number already exists."


class InvalidCredentials(DomainError):
    status_code = 401
    code = "invalid_credentials"
    message = "Invalid email or password."


class AccountLocked(DomainError):
    status_code = 429
    code = "account_locked"
    message = "Too many failed login attempts. Try again later."


class NotAuthenticated(DomainError):
    status_code = 401
    code = "not_authenticated"
    message = "Authentication required."


class InvalidQuery(DomainError):
    status_code = 400
    code = "invalid_query"
    message = "Invalid query parameters."


class UnsupportedFileType(DomainError):
    status_code = 415
    code = "unsupported_file_type"
    message = "That file type is not accepted."


class FileTooLarge(DomainError):
    status_code = 413
    code = "file_too_large"
    message = "That file is too large."


class NotGigOwner(DomainError):
    status_code = 403
    code = "not_gig_owner"
    message = "Only the student who posted this gig can do that."


class CannotApplyToOwnGig(DomainError):
    status_code = 400
    code = "cannot_apply_to_own_gig"
    message = "You cannot apply to a gig you posted."


class AlreadyApplied(DomainError):
    status_code = 409
    code = "already_applied"
    message = "You have already applied to this gig."


class GigNotOpen(DomainError):
    status_code = 409
    code = "gig_not_open"
    message = "This gig is no longer accepting applications."


class ApplicationNotFound(DomainError):
    status_code = 404
    code = "application_not_found"
    message = "Application not found."


class InvalidStatusTransition(DomainError):
    status_code = 409
    code = "invalid_status_transition"
    message = "That status change is not allowed."


class ContractNotFound(DomainError):
    status_code = 404
    code = "contract_not_found"
    message = "Contract not found."


class ContractAlreadyExists(DomainError):
    status_code = 409
    code = "contract_already_exists"
    message = "A contract already exists for this gig award."


class InsufficientFunds(DomainError):
    status_code = 409
    code = "insufficient_funds"
    message = "Your available balance does not cover this amount. Add funds in your wallet first."


class EscrowConflict(DomainError):
    status_code = 409
    code = "escrow_conflict"
    message = "The escrow for this contract is not in a state that allows that."


class IdempotencyKeyReused(DomainError):
    status_code = 422
    code = "idempotency_key_reused"
    message = "This Idempotency-Key was already used for a different request."


class NotContractWorker(DomainError):
    status_code = 403
    code = "not_contract_worker"
    message = "Only the worker on this contract can do that."


class NotContractPoster(DomainError):
    status_code = 403
    code = "not_contract_poster"
    message = "Only the poster on this contract can do that."


class RevisionLimitReached(DomainError):
    status_code = 409
    code = "revision_limit_reached"
    message = "This contract has used all of its revisions."


class InvalidSignature(DomainError):
    status_code = 403
    code = "invalid_signature"
    message = "This link is invalid or has expired."


class ObjectAlreadyExists(DomainError):
    status_code = 409
    code = "object_already_exists"
    message = "A file has already been uploaded to this link."


class UploadNotFound(DomainError):
    status_code = 422
    code = "upload_not_found"
    message = "No uploaded file was found for this deliverable. Upload it first."


class DeliverableHashMismatch(DomainError):
    status_code = 422
    code = "deliverable_hash_mismatch"
    message = "The uploaded file does not match the hash you sent."


class AdminOnly(DomainError):
    status_code = 403
    code = "admin_only"
    message = "Only an administrator can do that."


class AdminIsParty(DomainError):
    status_code = 403
    code = "admin_is_party"
    message = "An administrator cannot rule on a dispute they are part of."


class DisputeNotFound(DomainError):
    status_code = 404
    code = "dispute_not_found"
    message = "Dispute not found."


class InvalidSplit(DomainError):
    status_code = 422
    code = "invalid_split"
    message = "A split must give the worker more than nothing and less than the full amount."


class GigNotFound(DomainError):
    status_code = 404
    code = "gig_not_found"
    message = "Gig not found."


class ContractNotSettled(DomainError):
    status_code = 409
    code = "contract_not_settled"
    message = "A contract can be rated once it has been settled."


class AlreadyRated(DomainError):
    status_code = 409
    code = "already_rated"
    message = "You have already rated this contract."


class UserNotFound(DomainError):
    status_code = 404
    code = "user_not_found"
    message = "User not found."


class GigNotEditable(DomainError):
    status_code = 409
    code = "gig_not_editable"
    message = "Only an open gig that has not been awarded can be changed."


class NotApplicant(DomainError):
    status_code = 403
    code = "not_applicant"
    message = "Only the student who applied can do that."


class NoCounterOffer(DomainError):
    status_code = 409
    code = "no_counter_offer"
    message = "There is no counter-offer on this application to accept."


class GigCannotBeTakenDown(DomainError):
    status_code = 409
    code = "gig_cannot_be_taken_down"
    message = (
        "Only an open gig can be taken down. An awarded gig is settled through its contract."
    )


class CannotChangeOwnRole(DomainError):
    status_code = 409
    code = "cannot_change_own_role"
    message = "Administrators cannot change their own role. Ask another administrator."


class MediaNotFound(DomainError):
    status_code = 404
    code = "media_not_found"
    message = "That file does not exist."


class PaymentNotFound(DomainError):
    status_code = 404
    code = "payment_not_found"
    message = "That payment was not found."


class PaymentGatewayError(DomainError):
    status_code = 502
    code = "payment_gateway_error"
    message = "The payment gateway could not be reached. Try again shortly."


class SimulatedDepositsDisabled(DomainError):
    status_code = 409
    code = "simulated_deposits_disabled"
    message = "Add funds by paying through the payment gateway."
