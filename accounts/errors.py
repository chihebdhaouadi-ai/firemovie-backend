from rest_framework.exceptions import APIException


class ProfileError(APIException):
    status_code = 400

    def __init__(self, code, detail):
        super().__init__(detail=detail, code=code)


class GoogleSignInError(APIException):
    def __init__(self, code, detail, status_code=400):
        self.status_code = status_code
        super().__init__(detail=detail, code=code)
