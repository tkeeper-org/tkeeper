package fixture.security

import org.exploit.keeper.service.db.RocksKeyDB
import org.exploit.keeper.model.internal.key.IntegrityVersionState
import org.exploit.keeper.service.db.ops.dek.DekOps
import org.rocksdb.Transaction

class KotlinDirectCaller {
    fun invoke(db: RocksKeyDB, tx: Transaction) = db.readIntegrityVersionState(tx)
}

class KotlinReferenceCaller {
    fun reference(db: RocksKeyDB): (Transaction) -> IntegrityVersionState = db::readIntegrityVersionState
}

class KotlinDefaultCaller {
    fun invoke(db: RocksKeyDB, ops: DekOps) = db.writeIdentityIntegrityKey(Byte.MIN_VALUE, byteArrayOf(), byteArrayOf(), ops)
}
