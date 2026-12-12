package fixture.security

import org.exploit.keeper.service.db.RocksKeyDB
import org.exploit.keeper.model.internal.key.IntegrityVersionState
import org.rocksdb.Transaction

class KotlinDirectCaller {
    fun invoke(db: RocksKeyDB, tx: Transaction) = db.readIntegrityVersionState(tx)
}

class KotlinReferenceCaller {
    fun reference(db: RocksKeyDB): (Transaction) -> IntegrityVersionState = db::readIntegrityVersionState
}

class KotlinDefaultCaller {
    fun invoke(db: RocksKeyDB, tx: Transaction) =
        db.writeIdentityIntegrityKey(tx, Byte.MIN_VALUE, byteArrayOf(), byteArrayOf())
}
