class Redemption:
    @classmethod
    def exists(cls, user_id, coupon_id):
        return False

    @classmethod
    def create(cls, user_id, coupon_id):
        return (user_id, coupon_id)
